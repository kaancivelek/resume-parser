import utils.pdf2text as pdf2text
import spacy
from spacy.matcher import Matcher
import re
import multiprocessing as mp
import json
import concurrent.futures
import glob
import os
import traceback

# Worker-specific instances
nlp = None
matcher = None
skills_data_lower = None

def init_worker():
    """
    Her worker için model ve skills veritabanını yükler.
    
    KRİTİK: Relative path sorunu için script'in dizinini kullanır.
    Windows spawn mode'da cwd farklı olabilir.
    """
    global nlp, matcher, skills_data_lower

    # Script'in bulunduğu dizini baz al (cwd'ye güvenme)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    skills_path = os.path.join(base_dir, 'utils', 'skills_db.txt')

    print(f"[WORKER] PID={os.getpid()} | CWD={os.getcwd()} | skills_path={skills_path}")

    try:
        nlp = spacy.load('en_core_web_sm')
        # Matcher'ı burada sadece oluştur, NAME pattern'i extract_name içinde eklenecek
        matcher = Matcher(nlp.vocab)
    except Exception as e:
        print(f"[WORKER ERROR] spaCy yüklenemedi: {e}")
        raise

    try:
        with open(skills_path, 'r', encoding='utf-8') as f:
            skills_data = f.read().splitlines()
        skills_data_lower = {
            str(skill).lower().strip(): str(skill).strip()
            for skill in skills_data if skill.strip()
        }
        print(f"[WORKER] {len(skills_data_lower)} skill yüklendi.")
    except FileNotFoundError:
        print(f"[WORKER ERROR] skills_db.txt bulunamadı: {skills_path}")
        skills_data_lower = {}


def extract_name(resume_text):
    """
    spaCy matcher ile isim çıkarır.
    
    HATA: Her çağrıda 'NAME' pattern tekrar ekleniyordu → UserWarning ve
    potansiyel yavaşlama. Çözüm: önce mevcut pattern'i temizle.
    """
    nlp_text = nlp(resume_text)
    
    # Her çağrıda yeni bir Matcher oluştur (global matcher yerine)
    # Böylece duplicate pattern hatası olmaz
    local_matcher = Matcher(nlp.vocab)
    pattern = [{'POS': 'PROPN'}, {'POS': 'PROPN'}]
    local_matcher.add('NAME', patterns=[pattern])
    matches = local_matcher(nlp_text)

    for match_id, start, end in matches:
        span = nlp_text[start:end]
        if 'name' not in span.text.lower():
            return span.text
    return None


def extract_mobile_number(text):
    mob_num_regex = r'''(\+\d{1,3}[-\s]?)?(\(?\d{3}\)?[-\s.]?)(\d{3}[-\s.]?\d{4})'''
    phone = re.findall(re.compile(mob_num_regex), text)
    if phone:
        number = ''.join([''.join(p) for p in phone[:1]])
        number = re.sub(r'[\s\-\.]', '', number)
        return number if number else None
    return None


def extract_email(text):
    email_matches = re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", text)
    if email_matches:
        return email_matches[0].strip()
    return None


def extract_skills(resume_text):
    if not skills_data_lower:
        return []
    
    nlp_text = nlp(resume_text)
    tokens = [token.text for token in nlp_text if not token.is_stop]
    found = set()

    for chunk in nlp_text.noun_chunks:
        key = chunk.text.lower().strip()
        if key in skills_data_lower:
            found.add(skills_data_lower[key])

    for word in tokens:
        key = word.lower().strip()
        if key in skills_data_lower:
            found.add(skills_data_lower[key])

    return list(found)


def extract_gpa(text):
    gpa_regex = r'(?i)\b(?:gpa|c\.?g\.?p\.?a|not ortalaması)\b[\s:]*([0-4](?:\.\d{1,2})?(?:\s*/\s*[45](?:\.0)?)?)'
    matches = re.findall(gpa_regex, text)
    return matches[0].strip() if matches else None


def extract_section(text, start_keywords, end_keywords):
    lines = text.split('\n')
    section_text = []
    in_section = False

    for line in lines:
        upper_line = line.strip().upper()
        if not in_section:
            if any(kw in upper_line for kw in start_keywords) and len(upper_line.split()) < 5:
                in_section = True
        else:
            if any(kw in upper_line for kw in end_keywords) and len(upper_line.split()) < 5:
                break
            section_text.append(line)

    return "\n".join(section_text)


def extract_education_info(text):
    edu_keywords = ["EDUCATION", "EĞİTİM"]
    end_keywords = ["EXPERIENCE", "EMPLOYMENT", "SKILLS", "PROJECTS", "PROJECT",
                    "CERTIFICATIONS", "WORK HISTORY", "DENEYİM",
                    "YETENEKLER", "PROJELER", "İLGİ ALANLARI", "LEADERSHIP",
                    "ACTIVITIES", "INTERESTS"]

    edu_text = extract_section(text, edu_keywords, end_keywords)
    if not edu_text.strip():
        edu_text = text

    nlp_text = nlp(edu_text)
    unis = []

    for ent in nlp_text.ents:
        if ent.label_ == 'ORG' and any(
            w in ent.text.lower()
            for w in ['university', 'college', 'institute', 'üniversite', 'teknik']
        ):
            unis.append(ent.text)

    if not unis:
        matches = re.findall(
            r'(?i)[a-zA-ZçğıöşüÇĞİÖŞÜ\s]+(?:University|Institute|College|Üniversitesi)',
            edu_text
        )
        unis.extend([m.strip() for m in matches])

    # Diploma / bölüm adı — "B.Sc. in Software Engineering" veya "in X Engineering" formatı
    degree = None
    degree_match = re.search(
        r'(?:B\.?Sc\.?|M\.?Sc\.?|B\.?A\.?|M\.?A\.?|Ph\.?D\.?|Bachelor|Master|Lisans|Yüksek Lisans)'        r'(?:\s+in)?\s+([A-ZÇĞİÖŞÜa-zçğışöüü &]+(?:Engineering|Science|Arts|Computing|Technology|Mühendisliği|Bilgisayar)?)',
        edu_text, re.IGNORECASE
    )
    if degree_match:
        degree = degree_match.group(1).strip().rstrip('.')

    return {"universities": list(set(unis)), "degree": degree}


def extract_experience_info(text):
    exp_keywords = ["EXPERIENCE", "EMPLOYMENT", "WORK HISTORY", "DENEYİM",
                    "İŞ TECRÜBESİ", "WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE"]
    end_keywords = ["EDUCATION", "EĞİTİM", "SKILLS", "PROJECTS", "PROJECT",
                    "CERTIFICATIONS", "YETENEKLER", "PROJELER", "İLGİ ALANLARI",
                    "REFERENCES", "LANGUAGES", "CERTIFICATES", "LEADERSHIP",
                    "ACTIVITIES", "INTERESTS"]

    exp_text = extract_section(text, exp_keywords, end_keywords)

    if not exp_text.strip():
        return [], []

    # Tarih pattern — "September 2021 – June 2022" veya "2021 - 2022"
    date_pattern = re.compile(
        r'\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?'        r'|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?'        r'|oca|şub|nis|haz|tem|ağu|eyl|eki|kas|ara)\w*\s+\d{4}'        r'|\d{4}\s*[-–—]\s*(?:\d{4}|present|günümüz|halen|current)',
        re.IGNORECASE
    )

    workplaces = []
    lines = exp_text.split('\n')

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        # Bu satır tarih içeriyorsa → 1 veya 2 satır üstü şirket adıdır
        if date_pattern.search(stripped):
            for offset in [2, 1]:
                if i - offset >= 0:
                    candidate = lines[i - offset].strip()
                    if (candidate
                            and not candidate.startswith(('•', '-', '*'))
                            and len(candidate.split()) <= 10
                            and candidate not in workplaces):
                        workplaces.append(candidate)
                        break

    exp_skills = extract_skills(exp_text)
    return workplaces, exp_skills


def extract_projects_info(text):
    proj_keywords = ["PROJECTS", "PROJECT", "PROJELER", "PROJE",
                     "PERSONAL PROJECTS", "ACADEMIC PROJECTS", "KEY PROJECTS"]
    end_keywords = ["EXPERIENCE", "EMPLOYMENT", "EDUCATION", "EĞİTİM", "SKILLS",
                    "CERTIFICATIONS", "YETENEKLER", "İLGİ ALANLARI",
                    "REFERENCES", "LANGUAGES", "CERTIFICATES", "LEADERSHIP",
                    "ACTIVITIES", "INTERESTS"]

    proj_text = extract_section(text, proj_keywords, end_keywords)

    if not proj_text.strip():
        return [], []

    project_names = []
    # "HAVIZ — Açıklama" veya "HAVIZ - Açıklama" formatı
    em_dash_pattern = re.compile(r'^([^—–\-\n]{2,40}?)\s*[—–]\s*', re.MULTILINE)
    for match in em_dash_pattern.finditer(proj_text):
        name = match.group(1).strip()
        if name and not name.startswith(('•', '-', '*')):
            project_names.append(name)

    # Em dash yoksa: bullet olmayan, kısa, büyük harfle başlayan satırlar
    if not project_names:
        for line in proj_text.split('\n'):
            stripped = line.strip()
            if (stripped
                    and stripped[0].isupper()
                    and len(stripped.split()) <= 8
                    and not stripped.startswith(('•', '-', '*'))):
                project_names.append(stripped)

    proj_keywords_found = extract_skills(proj_text)
    return list(dict.fromkeys(project_names)), proj_keywords_found


def process_cv(file_path):
    """
    Tek bir CV'yi işler.
    
    HATA YÖNETİMİ: Artık tam traceback basılıyor, sessiz hata yutma yok.
    """
    try:
        print(f"[INFO] İşleniyor: {file_path}")

        cv_text = pdf2text.get_Text(file_path)

        # Boş PDF kontrolü — en yaygın sessiz hata kaynağı
        if not cv_text or not cv_text.strip():
            print(f"[WARN] PDF boş veya okunamadı: {file_path}")
            return {"file": file_path, "error": "empty_text"}

        print(f"[DEBUG] {file_path} → {len(cv_text)} karakter okundu")

        name                         = extract_name(cv_text)
        mobile                       = extract_mobile_number(cv_text)
        email                        = extract_email(cv_text)
        skills                       = extract_skills(cv_text)
        gpa                          = extract_gpa(cv_text)
        education_info               = extract_education_info(cv_text)
        workplaces, exp_keywords     = extract_experience_info(cv_text)
        project_names, proj_keywords = extract_projects_info(cv_text)

        result = {
            "file": file_path,
            "name": name,
            "mobile": mobile,
            "email": email,
            "gpa": gpa,
            "education": {"universities": education_info["universities"], "degree": education_info["degree"]},
            "experience": {"workplaces": workplaces, "keywords": exp_keywords},
            "projects": {"names": project_names, "keywords": proj_keywords},
            "skills": skills,
        }
        print(f"[OK] Tamamlandı: {file_path}")
        return result

    except Exception as e:
        # Tam traceback — hangi satırda patladığını görmek için
        print(f"[ERROR] {file_path}:\n{traceback.format_exc()}")
        return {"file": file_path, "error": str(e)}


if __name__ == '__main__':
    mp.freeze_support()  # Windows için zorunlu

    # Script dizinini baz al — cwd güvenilmez
    script_dir = os.path.dirname(os.path.abspath(__file__))
    resume_dir = os.path.join(script_dir, 'resumes', '*.pdf')
    pdf_files = glob.glob(resume_dir)

    if not pdf_files:
        print(f"[WARN] '{resume_dir}' içinde PDF bulunamadı.")
    else:
        num_cores = max(1, mp.cpu_count() - 1)
        print(f"[INFO] {len(pdf_files)} CV bulundu. {num_cores} core ile başlıyor...")

        results = []
        errors  = []

        with concurrent.futures.ProcessPoolExecutor(
            max_workers=num_cores,
            initializer=init_worker
        ) as executor:
            future_to_cv = {
                executor.submit(process_cv, cv_file): cv_file
                for cv_file in pdf_files
            }

            for future in concurrent.futures.as_completed(future_to_cv):
                cv_file = future_to_cv[future]
                try:
                    data = future.result()
                    if data:
                        if 'error' in data:
                            errors.append(data)
                        else:
                            results.append(data)
                except Exception as exc:
                    print(f"[FATAL] {cv_file} → {traceback.format_exc()}")
                    errors.append({"file": cv_file, "error": str(exc)})

        # Başarılı sonuçları yaz
        output_file = os.path.join(script_dir, 'cv_results.json')
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=4, ensure_ascii=False)

        # Hatalı dosyaları ayrı yaz (debug için)
        if errors:
            error_file = os.path.join(script_dir, 'cv_errors.json')
            with open(error_file, 'w', encoding='utf-8') as f:
                json.dump(errors, f, indent=4, ensure_ascii=False)
            print(f"[WARN] {len(errors)} CV işlenemedi → {error_file}")

        print(f"[DONE] {len(results)}/{len(pdf_files)} CV işlendi → {output_file}")