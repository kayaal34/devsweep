## 🧹 DevSweep

*Silecek bir şey bulamıyorsan muhtemelen halının altına bakmamışsındır.*
*If you can't find anything to delete, you probably haven't looked under the rug.*

### 🆕 Bu sürümde / What's new

- ⬆ **Otomatik güncelleme.** Bundan sonraki sürümler kendiliğinden gelir: DevSweep yeni sürümü arka planda indirir, kapattığında kurar. Ayarlar → Güncellemeler'den kapatabilir ya da "Şimdi denetle" diyebilirsin.
- ⬆ **Auto-update.** Future versions arrive on their own: DevSweep downloads them in the background and installs them when you close it. Turn it off or "Check now" under Settings → Updates.
- 🌍 İngilizce arayüz (v0.2.0) / English UI (v0.2.0)


### ⬇ Nasıl kullanılır? / How to use

1. Aşağıdaki **Assets** bölümünden `DevSweep.exe` dosyasını indir. / Download `DevSweep.exe` from **Assets** below.
2. Çift tıkla, kurulum gerekmez. / Double-click it. No installation needed.
3. **"Windows bilgisayarınızı korudu"** çıkarsa **Ek bilgi → Yine de çalıştır**. Program imzasız olduğu için bu uyarı normal; kaynak kodun tamamı bu depoda.
   If you see **"Windows protected your PC"**, click **More info → Run anyway**. The app is unsigned, so this warning is expected; all of the source code is in this repository.
4. Hoş geldin turunu takip et. Sen onaylamadan hiçbir şey silinmez. / Follow the welcome tour. Nothing is deleted until you confirm.

### ✨ Neler var? / Features

- 10 kategori, 50'den fazla temizlik hedefi (npm, pnpm, pip, Gradle, Maven, Cargo, NuGet, Android SDK, JetBrains, VS Code, Playwright, Docker...)
- Kullanılmayan programlar: en son ne zaman açıldıkları ve tek tıkla kendi kaldırıcıları / Unused programs with last-opened dates
- Filtreler: arama, risk, "30 / 90 / 180 / 365+ gündür kullanılmayan" / Filters: search, risk, "unused 30/90/180/365+ days"
- Güvenli / Dikkat / Riskli etiketleri / Safe, Caution and Risky labels
- Animasyonlu sonuç ekranı, geçmiş, ayarlar, gizleme listesi / Animated results, history, settings, ignore list
- Geri Dönüşüm Kutusu'na gönderme seçeneği, her temizliğin kaydı / Optional Recycle Bin mode; every run is logged
- Komut satırı / CLI: `devsweep scan`, `devsweep clean`
