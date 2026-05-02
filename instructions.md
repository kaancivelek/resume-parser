# CV Grader - Kurulum ve Kullanım Kılavuzu

Bu proje, PDF formatındaki özgeçmişleri (CV) analiz ederek içindeki bilgileri (isim, iletişim, eğitim, deneyim, yetenekler) çıkaran bir Python uygulamasıdır.

## 1. Gereksinimler

- **Python 3.10+** (Python'un yüklü olduğundan emin olun)
- **Tesseract OCR** (Resim tabanlı PDF'leri okumak için gereklidir)

---

## 2. Tesseract OCR Kurulumu (Kritik)

Programın resim formatındaki PDF'leri okuyabilmesi için Tesseract OCR'ın bilgisayarınızda kurulu olması ve sistem yoluna (PATH) eklenmesi gerekir.

1.  **İndir:** [Tesseract installer for Windows](https://github.com/UB-Mannheim/tesseract/wiki) adresinden son sürüm `.exe` dosyasını indirin.
2.  **Kur:** Yükleyiciyi çalıştırın. Kurulum dizini olarak şurayı seçin (veya varsayılan bırakın):
    `C:\Program Files\Tesseract-OCR`
3.  **Sistem Değişkenlerine Ekle:**
    - Başlat menüsüne "Ortam Değişkenleri" (Environment Variables) yazın ve "Sistem ortam değişkenlerini düzenleyin"i seçin.
    - "Ortam Değişkenleri" butonuna tıklayın.
    - "Sistem değişkenleri" panelinde `Path` değişkenini bulun ve "Düzenle"ye tıklayın.
    - "Yeni" butonuna tıklayın ve şu yolu yapıştırın:
      `C:\Program Files\Tesseract-OCR`
    - Tüm pencereleri "Tamam" diyerek kapatın.
4.  **Doğrula:** Bir terminal (CMD veya PowerShell) açın ve `tesseract --version` yazın. Hata almıyorsanız kurulum başarılıdır.

---

## 3. Proje Kurulumu

Terminal üzerinden proje dizinine gidin ve aşağıdaki adımları izleyin:

### A. Kütüphaneleri Yükle
```bash
pip install -r requirements.txt
```

### B. Dil Modelini İndir (spaCy)
```bash
python -m spacy download en_core_web_sm
```

---

## 4. Kullanım

1.  İşlenecek PDF dosyalarını `resumes/` klasörüne kopyalayın.
2.  Uygulamayı çalıştırın:
```bash
python cv_parser.py
```
3.  Sonuçlar `cv_results.json` dosyasına kaydedilecektir. İşlenemeyen dosyalar olursa `cv_errors.json` dosyasından hataları kontrol edebilirsiniz.

---

## Yaygın Hatalar ve Çözümleri

- **"Can't find model 'en_core_web_sm'":** `python -m spacy download en_core_web_sm` komutunu çalıştırdığınızdan emin olun.
- **"TesseractNotFoundError":** Tesseract'ı kurduğunuzdan ve PATH'e eklediğinizden emin olun.
- **"add() takes exactly 2 positional arguments":** Bu genellikle eski bir spaCy sürümü veya Matcher kullanımıyla ilgilidir. Script son sürüme göre güncellenmiştir.
