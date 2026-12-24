import os
import json
import xml.etree.ElementTree as ET
from datetime import datetime
import requests
from bs4 import BeautifulSoup

# ==========================================================
# 그린잡 레이더 실시간 수집 일꾼 (GitHub Actions 자동 실행용)
# 대상: 잡알리오(API) + 나라일터(API) + 클린아이(웹)
# ==========================================================

DATA_GO_KR_KEY = os.environ.get("DATA_GO_KR_KEY", "")
OUTPUT_FILE = "jobs.json"

CERT_KEYWORDS = [
    "종자기사", "식물보호기사", "유기농업기사",
    "종자산업기사", "식물보호산업기사", "유기농업산업기사",
    "농산물품질관리사", "나무의사"
]

JOB_KEYWORDS = [
    "농업", "농정", "농촌", "작물", "원예", "스마트팜", "도시농업", "치유농업", "직불",
    "종자", "품종", "육묘", "시험포", "포장관리", "유전자원", "재배시험",
    "식물보호", "병해충", "방제", "수목", "녹지", "조경", "공원관리", "검역", "잔디", "산림보호", "농약판매",
    "유기농", "친환경", "토양", "농산물품질", "잔류농약", "생태복원", "농촌지도",
    "농수산", "유통관리", "도매시장", "수출지원", "국립공원지킴이"
]

# 불필요한 직무 정밀 차단 (운전직, 병원, 변호사, 수익시설 등)
EXCLUDE_KEYWORDS = [
    "경비", "미화", "청소", "운전원", "운전직", "운전.운송", "화물운송", "탑차",
    "조리", "간호", "보육", "임상병리", "보건직", "보건.의료", "전산지원", "정보처리기사",
    "변호사", "매입기술", "공사원가", "수익시설", "금융.보험"
]

ALLOWED_REGIONS = [
    "원주", "횡성", "제천", "여주", "양평", "단양", "홍천",
    "평창", "이천", "영주", "풍기", "서울", "청량리", "상봉",
    "충주", "강릉", "영월", "용인", "안동", "안성", "춘천", "성남",
    "강원", "구리", "남양주", "수원", "하남", "부산", "양산", "전국"
]

MUST_CATCH_ORGS = [
    "국립종자원", "국립농산물품질관리원", "농촌진흥청", "고령지농업연구소",
    "국립산림품종관리센터", "농림축산검역본부", "산림항공본부", "국립공원공단",
    "치악산국립공원", "한국농어촌공사", "한국농수산식품유통공사", "농정원",
    "축산물품질평가원", "농협", "구리농수산물공사"
]


def detect_category(title, content=""):
    t = f"{title} {content}".lower()
    if any(k in t for k in ["종자", "품종", "육묘", "시험포", "유전자원", "재배"]):
        return "종자·연구"
    if any(k in t for k in ["식물보호", "병해충", "방제", "수목", "녹지", "조경", "검역", "잔디", "산림"]):
        return "식물보호·산림"
    if any(k in t for k in ["유기농", "친환경", "토양", "농산물품질", "잔류농약", "생태", "지킴이"]):
        return "유기농·품질"
    if any(k in t for k in ["농수산", "유통", "도매시장", "수출", "인턴", "경영", "사무"]):
        return "유통·경영융합"
    return "농업·농정"


def is_matched(title, content="", region="", org=""):
    full_text = f"{title} {content} {org}".lower()
    region_org = f"{region} {title} {org}"

    # 1. 제외 키워드가 있으면 무조건 탈락
    if any(ex.lower() in full_text for ex in EXCLUDE_KEYWORDS):
        return False

    has_cert = any(c.lower() in full_text for c in CERT_KEYWORDS)
    has_job = any(k.lower() in full_text for k in JOB_KEYWORDS)
    is_must_org = any(o in org for o in MUST_CATCH_ORGS)

    # 2. 자격증 또는 핵심 직무 키워드 필수 (단, 핵심 농업 기관은 예외 허용)
    if not (has_cert or has_job or is_must_org):
        return False

    # 3. 허용 권역 확인
    if not (any(r in region_org for r in ALLOWED_REGIONS) or is_must_org):
        return False

    return True


def format_date(raw):
    s = str(raw or "").strip().replace(".", "-")
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s[:10] if len(s) >= 10 else "상세참조"


def fetch_jobalio():
    results = []
    if not DATA_GO_KR_KEY:
        print("DATA_GO_KR_KEY 환경변수가 없습니다.")
        return results

    try:
        res = requests.get(
            "https://apis.data.go.kr/1051000/recruitment/list",
            params={"serviceKey": DATA_GO_KR_KEY, "pageNo": 1, "numOfRows": 100, "resultType": "json"},
            timeout=20
        )
        data = res.json()
        for item in data.get("result", []):
            title = item.get("recrutPbancTtl", "")
            org = item.get("instNm", "")
            content = f"{item.get('ncsCdNmLst', '')} {item.get('prefCondCn', '')} {item.get('aplyQlfcCn', '')}"
            region = item.get("workRgnNmLst", "상세참조")
            if not is_matched(title, content, region, org):
                continue

            results.append({
                "id": f"ALIO_{item.get('recrutPblntSn', '')}",
                "source": "잡알리오 (실시간)",
                "sourceId": "jobalio",
                "org": org,
                "title": title,
                "region": region,
                "type": item.get("hireTypeNmLst", "공공기관"),
                "category": detect_category(title, content),
                "deadline": format_date(item.get("pbancEndYmd")),
                "posted": format_date(item.get("pbancBgngYmd")) or datetime.now().strftime("%Y-%m-%d"),
                "salary": "",
                "url": item.get("srcUrl") or f"https://job.alio.go.kr/recruitview.do?idx={item.get('recrutPblntSn', '')}",
                "summary": content.strip()[:220] or "잡알리오 실시간 수집 공고입니다.",
                "requirements": [x.strip() for x in str(item.get("ncsCdNmLst", "")).split(",") if x.strip()][:4],
                "isExpanded": False
            })
    except Exception as e:
        print("잡알리오 수집 오류:", e)
    return results


def fetch_gojobs():
    results = []
    if not DATA_GO_KR_KEY:
        return results

    try:
        res = requests.get(
            "https://apis.data.go.kr/1310000/gojobs/list",
            params={"serviceKey": DATA_GO_KR_KEY, "pageNo": 1, "numOfRows": 100},
            timeout=20
        )
        root = ET.fromstring(res.text)
        for item in root.findall(".//item"):
            def txt(tag):
                el = item.find(tag)
                return el.text.strip() if el is not None and el.text else ""

            sn = txt("empmnPblno") or txt("id")
            title = txt("empmnSj")
            org = txt("instNm")
            region = txt("workAreaNm") or "상세참조"
            content = f"{txt('rcritRealmNm')} {txt('qlfReqCn')}"
            if not title or not is_matched(title, content, region, org):
                continue

            results.append({
                "id": f"GOJOBS_{sn}",
                "source": "나라일터 (실시간)",
                "sourceId": "gojobs",
                "org": org,
                "title": title,
                "region": region,
                "type": "기간제/임기제",
                "category": detect_category(title, content),
                "deadline": format_date(txt("rceptEndDe")),
                "posted": format_date(txt("rceptBgngDe")) or datetime.now().strftime("%Y-%m-%d"),
                "salary": "",
                "url": f"https://www.gojobs.go.kr/apmView.do?empmnPblno={sn}",
                "summary": content.strip()[:220] or "나라일터 실시간 수집 공고입니다.",
                "requirements": [txt("rcritRealmNm")] if txt("rcritRealmNm") else [],
                "isExpanded": False
            })
    except Exception as e:
        print("나라일터 수집 오류:", e)
    return results


def fetch_cleaneye():
    results = []
    try:
        res = requests.get(
            "https://job.cleaneye.go.kr/user/recruit/selectRecruitList.do",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=20
        )
        soup = BeautifulSoup(res.text, "html.parser")
        for row in soup.select("table tbody tr"):
            cols = row.find_all("td")
            link = row.find("a")
            if len(cols) < 5 or not link:
                continue
            title = link.get_text(strip=True)
            org = cols[1].get_text(strip=True)
            region = cols[2].get_text(strip=True)
            deadline = format_date(cols[4].get_text(strip=True))
            if not is_matched(title, org, region, org):
                continue

            href = link.get("href", "")
            url = f"https://job.cleaneye.go.kr{href}" if href.startswith("/") else "https://job.cleaneye.go.kr"
            results.append({
                "id": f"CLEANEYE_{abs(hash(org + title))}",
                "source": "클린아이 (실시간)",
                "sourceId": "cleaneye",
                "org": org,
                "title": title,
                "region": region,
                "type": "공공기관",
                "category": detect_category(title, org),
                "deadline": deadline,
                "posted": datetime.now().strftime("%Y-%m-%d"),
                "salary": "",
                "url": url,
                "summary": "클린아이 잡플러스 지방공기업·출자·출연기관 실시간 수집 공고입니다.",
                "requirements": [],
                "isExpanded": True
            })
    except Exception as e:
        print("클린아이 수집 오류:", e)
    return results


def main():
    all_jobs = fetch_jobalio() + fetch_gojobs() + fetch_cleaneye()
    seen = set()
    unique_jobs = []
    for job in all_jobs:
        if job["id"] not in seen:
            seen.add(job["id"])
            unique_jobs.append(job)

    payload = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "count": len(unique_jobs),
        "jobs": unique_jobs
    }
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"수집 완료: 총 {len(unique_jobs)}건 -> {OUTPUT_FILE} 저장됨")


if __name__ == "__main__":
    main()
