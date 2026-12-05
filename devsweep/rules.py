"""Catalog of cleanup targets.

Each Rule describes one kind of developer junk: where it lives on each OS,
how risky it is to delete, and what happens after deletion.

Path templates may use:
  {home}      user home folder
  {local}     %LOCALAPPDATA% (Windows) / ~/.cache (Linux) / ~/Library/Caches (macOS)
  {roaming}   %APPDATA% (Windows) / ~/.config (Linux) / ~/Library/Application Support (macOS)
  {temp}      system temp folder
  {windir}    C:\\Windows
and glob wildcards (*, ?). Every existing match is part of the rule.
"""
from __future__ import annotations
from .i18n import _

from dataclasses import dataclass, field

# Risk levels
SAFE = "safe"          # pure cache, rebuilt automatically, nothing is lost
CAUTION = "caution"    # re-downloaded on next use (can be many GB / slow)
RISKY = "risky"        # may contain user data (emulator state, models)

# Categories (display order)
CATEGORIES = [
    ("pkg", _("Paket önbellekleri")),
    ("android", _("Emülatör ve SDK'lar")),
    ("ide", _("IDE ve editörler")),
    ("tools", _("Test ve AI araçları")),
    ("apps", _("Tarayıcı ve uygulamalar")),
    ("system", _("Geçici dosyalar")),
    ("docker", "Docker"),
    ("files", _("Büyük ve eski dosyalar")),
    ("projects", _("Proje artıkları")),
    ("programs", _("Kullanılmayan programlar")),
]


# Plain-language explanation shown at the top of each category:
# (what it is, what happens if you delete it)
CATEGORY_INFO = {
    "pkg": (_("npm, pip, Gradle gibi araçlar indirdikleri her paketin bir kopyasını saklar; bir dahaki "
            "kurulum hızlı olsun diye. Zamanla birkaç GB'a ulaşır."),
            _("Silersen hiçbir şey bozulmaz. Bir paket tekrar gerekirse internetten yeniden indirilir; "
            "sadece ilk kurulum biraz yavaş olur.")),
    "android": (_("Android emülatörleri (sanal telefonlar), onların Android sürüm imajları, eski SDK "
                "sürümleri ve Android Studio'nun güncellemelerden kalan eski klasörleri."),
                _("Önbellekler kendiliğinden yeniden oluşur. Bir emülatörü silersen içindeki uygulamalar "
                "ve veriler gider; gerekirse Android Studio'dan yeni bir tane kurulur.")),
    "ide": (_("VS Code, JetBrains ve Visual Studio gibi editörlerin hız için tuttuğu önbellek, indeks ve "
            "log dosyaları. Eski sürümlere ait klasörler de burada birikir."),
            _("Ayarların ve eklentilerin silinmez. Editör bir sonraki açılışta önbelleğini yeniden "
            "oluşturur; ilk açılış biraz uzun sürebilir.")),
    "tools": (_("Test araçlarının indirdiği tarayıcılar (Playwright, Cypress), Electron dosyaları ve "
              "indirilmiş yapay zekâ modelleri. Tek başına birkaç GB olabilir."),
              _("Araç tekrar kullanıldığında gerekenleri yeniden indirir. AI modelleri çok büyük olabilir; "
              "kullandığın bir modeli silersen indirmesi uzun sürer.")),
    "apps": (_("Chrome, Edge, Discord, Slack ve Spotify gibi programların sayfaları ve görselleri hızlı "
             "açmak için biriktirdiği önbellek."),
             _("Şifrelerin, geçmişin, çerezlerin ve mesajların silinmez. Siteler ve uygulamalar ilk "
             "açılışta biraz daha yavaş yüklenebilir.")),
    "system": (_("Programların çalışırken oluşturup sonra unuttuğu geçici dosyalar, çökme raporları ve "
               "Geri Dönüşüm Kutusu."),
               _("Geçici dosyalar zaten gereksizdir; kullanımda olanlar ve son 24 saattekiler atlanır. "
               "Geri Dönüşüm Kutusu boşaltılınca içindekiler geri getirilemez.")),
    "docker": (_("Durmuş konteynerler, hiçbir konteynerin kullanmadığı imajlar ve Docker'ın derleme "
               "önbelleği."),
               _("Çalışan konteynerlerine ve volume'lardaki verilerine dokunulmaz. Silinen bir imaj "
               "gerekirse 'docker pull' ile yeniden indirilir.")),
    "files": (_("İndirilenler'de duran kurulum dosyaları (.exe, .msi, .zip, .iso). Bunlar sadece programı "
              "kurarken işe yarar; kurulumdan sonra boşuna yer kaplar. Ayrıca unuttuğun çok büyük dosyalar."),
              _("Program zaten kuruluysa kurulum dosyasını silmek ona zarar vermez; tekrar lazım olursa "
              "sitesinden yeniden indirirsin. Büyük dosyalar kişisel olabilir, silmeden önce bak.")),
    "projects": (_("Projelerinin içinde, kurulumla veya derlemeyle oluşan klasörler: node_modules, .venv, "
                 "build, target... Senin yazdığın kod bunların içinde değildir."),
                 _("Kodun güvende. Projeye geri döndüğünde 'npm install' veya 'flutter build' gibi tek bir "
                 "komutla bu klasörler yeniden oluşur. Uzun süredir açmadığın projelerle başla.")),
    "programs": (_("Bilgisayarındaki kurulu programlar ve en son ne zaman açıldıkları. Aylardır açmadığın "
                 "programlar diskte boşuna yer kaplar."),
                 _("Kaldır'a basınca programın kendi kaldırıcısı açılır. Program ve dosyaları gider; "
                 "gerekirse yeniden kurabilirsin. Emin olmadığın bir programı kaldırma.")),
}


@dataclass
class Rule:
    id: str
    name: str
    category: str
    risk: str
    description: str
    windows: list[str] = field(default_factory=list)
    macos: list[str] = field(default_factory=list)
    linux: list[str] = field(default_factory=list)
    # How matches become selectable items:
    #   "none"     all matches form one item
    #   "match"    every glob match is its own item (one per emulator, per model)
    #   "children" every child folder of each match is its own item (per version)
    itemize: str = "none"
    # With itemize="children": only children whose name matches one of these
    # globs (protects e.g. the Chrome folder next to Android Studio's).
    child_glob: list[str] = field(default_factory=list)
    # With itemize="children": the newest version of each product is flagged
    # as "in use" and raised to RISKY so it is never selected by default.
    mark_latest: bool = False
    # Extra file deleted together with a match: the match path with its
    # extension replaced by this one (an emulator's "Pixel.avd" + "Pixel.ini").
    companion_ext: str = ""
    # Only delete the *contents* of the folder, keep the folder itself.
    contents_only: bool = False
    # Skip files modified in the last N hours (for temp folders in use).
    min_age_hours: float = 0
    # Program whose running instance should be closed first (warning only).
    process_hint: str = ""


RULES: list[Rule] = [
    # ---------------------------------------------------------------- pkg
    Rule("npm", _("npm önbelleği"), "pkg", SAFE,
         _("npm'in indirilen paket kopyaları. Gerektiğinde yeniden indirilir."),
         windows=["{local}/npm-cache", "{roaming}/npm-cache"],
         macos=["{home}/.npm/_cacache"], linux=["{home}/.npm/_cacache"]),
    Rule("yarn", _("Yarn önbelleği"), "pkg", SAFE,
         _("Yarn paket önbelleği."),
         windows=["{local}/Yarn/Cache"], macos=["{local}/Yarn"], linux=["{local}/yarn"]),
    Rule("pnpm", _("pnpm deposu"), "pkg", CAUTION,
         "pnpm'in global paket deposu. Silinirse projeler bir sonraki "
         "'pnpm install' ile paketleri yeniden indirir.",
         windows=["{local}/pnpm/store", "{local}/pnpm-cache"],
         macos=["{home}/Library/pnpm/store"], linux=["{home}/.local/share/pnpm/store"]),
    Rule("bun", _("Bun önbelleği"), "pkg", SAFE, _("Bun paket önbelleği."),
         windows=["{home}/.bun/install/cache"], macos=["{home}/.bun/install/cache"],
         linux=["{home}/.bun/install/cache"]),
    Rule("pip", _("pip önbelleği"), "pkg", SAFE, _("Python pip indirme önbelleği."),
         windows=["{local}/pip/cache"], macos=["{local}/pip"], linux=["{local}/pip"]),
    Rule("uv", _("uv önbelleği"), "pkg", SAFE, _("Python uv paket önbelleği."),
         windows=["{local}/uv/cache"], macos=["{local}/uv"], linux=["{local}/uv"]),
    Rule("poetry", _("Poetry önbelleği"), "pkg", SAFE, _("Poetry paket önbelleği."),
         windows=["{local}/pypoetry/Cache"], macos=["{local}/pypoetry"],
         linux=["{local}/pypoetry"]),
    Rule("conda", _("Conda paket arşivleri"), "pkg", CAUTION,
         _("Conda'nın indirdiği paket arşivleri (pkgs). Kurulu ortamlar etkilenmez "
         "ama 'conda clean -a' daha güvenlidir."),
         windows=["{home}/anaconda3/pkgs", "{home}/miniconda3/pkgs"],
         macos=["{home}/anaconda3/pkgs", "{home}/miniconda3/pkgs"],
         linux=["{home}/anaconda3/pkgs", "{home}/miniconda3/pkgs"]),
    Rule("nuget-cache", _("NuGet HTTP önbelleği"), "pkg", SAFE, _(".NET NuGet indirme önbelleği."),
         windows=["{local}/NuGet/v3-cache", "{local}/NuGet/Cache", "{local}/NuGet/plugins-cache"],
         macos=["{local}/NuGet/v3-cache"], linux=["{local}/NuGet/v3-cache"]),
    Rule("nuget-packages", _("NuGet global paketleri"), "pkg", CAUTION,
         _(".NET projelerinin ortak paket klasörü. Sonraki derlemede yeniden indirilir."),
         windows=["{home}/.nuget/packages"], macos=["{home}/.nuget/packages"],
         linux=["{home}/.nuget/packages"]),
    Rule("gradle", _("Gradle önbelleği"), "pkg", CAUTION,
         _("Gradle bağımlılık ve derleme önbelleği. Android/Java projeleri ilk "
         "derlemede yeniden indirir."),
         windows=["{home}/.gradle/caches", "{home}/.gradle/daemon"],
         macos=["{home}/.gradle/caches", "{home}/.gradle/daemon"],
         linux=["{home}/.gradle/caches", "{home}/.gradle/daemon"],
         process_hint="java"),
    Rule("gradle-wrapper", _("Gradle sürümleri (wrapper)"), "pkg", CAUTION,
         _("Projelerin indirdiği Gradle dağıtımları. Her sürüm ayrı listelenir."),
         windows=["{home}/.gradle/wrapper/dists"], macos=["{home}/.gradle/wrapper/dists"],
         linux=["{home}/.gradle/wrapper/dists"], itemize="children"),
    Rule("maven", _("Maven deposu"), "pkg", CAUTION,
         _("Maven yerel deposu (.m2). Sonraki derlemede yeniden indirilir."),
         windows=["{home}/.m2/repository"], macos=["{home}/.m2/repository"],
         linux=["{home}/.m2/repository"]),
    Rule("cargo", _("Cargo (Rust) önbelleği"), "pkg", SAFE,
         _("Rust crate indirme önbelleği ve kaynakları."),
         windows=["{home}/.cargo/registry/cache", "{home}/.cargo/registry/src", "{home}/.cargo/git/checkouts"],
         macos=["{home}/.cargo/registry/cache", "{home}/.cargo/registry/src", "{home}/.cargo/git/checkouts"],
         linux=["{home}/.cargo/registry/cache", "{home}/.cargo/registry/src", "{home}/.cargo/git/checkouts"]),
    Rule("go-build", _("Go derleme önbelleği"), "pkg", SAFE, _("Go build cache."),
         windows=["{local}/go-build"], macos=["{home}/Library/Caches/go-build"],
         linux=["{local}/go-build"]),
    Rule("go-mod", _("Go modül önbelleği"), "pkg", CAUTION,
         _("İndirilen Go modülleri. Gerektiğinde yeniden indirilir."),
         windows=["{home}/go/pkg/mod"], macos=["{home}/go/pkg/mod"], linux=["{home}/go/pkg/mod"]),
    Rule("composer", _("Composer önbelleği"), "pkg", SAFE, _("PHP Composer önbelleği."),
         windows=["{local}/Composer"], macos=["{local}/composer"], linux=["{local}/composer"]),
    Rule("pub", _("Dart / Flutter pub önbelleği"), "pkg", CAUTION,
         _("Flutter paketleri. Sonraki 'flutter pub get' ile yeniden indirilir."),
         windows=["{local}/Pub/Cache"], macos=["{home}/.pub-cache"], linux=["{home}/.pub-cache"]),
    Rule("deno", _("Deno önbelleği"), "pkg", SAFE, _("Deno modül önbelleği."),
         windows=["{local}/deno"], macos=["{local}/deno"], linux=["{local}/deno"]),
    Rule("cocoapods", _("CocoaPods önbelleği"), "pkg", SAFE, _("iOS CocoaPods önbelleği."),
         macos=["{local}/CocoaPods"]),

    # ------------------------------------------------------------ android
    Rule("avd", _("Android emülatörleri (AVD)"), "android", RISKY,
         _("Her sanal cihaz ayrı listelenir. Silinen emülatördeki uygulamalar ve "
         "veriler kaybolur; Android Studio'dan yeniden oluşturulabilir."),
         windows=["{home}/.android/avd/*.avd"], macos=["{home}/.android/avd/*.avd"],
         linux=["{home}/.android/avd/*.avd"], process_hint="qemu-system",
         itemize="match", companion_ext=".ini"),
    Rule("android-sysimg", _("Android sistem imajları"), "android", CAUTION,
         _("Emülatörlerin kullandığı Android sürüm imajları (her biri 1-4 GB). "
         "Kullandığın emülatörün imajını silme; SDK Manager'dan tekrar indirilebilir."),
         windows=["{android_sdk}/system-images/*"],
         macos=["{android_sdk}/system-images/*"],
         linux=["{android_sdk}/system-images/*"], itemize="match"),
    Rule("android-platforms", _("Android SDK platformları"), "android", CAUTION,
         _("Eski Android API sürümleri. Projen hangi sürümü hedefliyorsa onu tut."),
         windows=["{android_sdk}/platforms"], macos=["{android_sdk}/platforms"],
         linux=["{android_sdk}/platforms"], itemize="children"),
    Rule("android-buildtools", _("Android build-tools sürümleri"), "android", CAUTION,
         _("Eski build-tools sürümleri. Gradle gerekirse yeniden indirir."),
         windows=["{android_sdk}/build-tools"], macos=["{android_sdk}/build-tools"],
         linux=["{android_sdk}/build-tools"], itemize="children", mark_latest=True),
    Rule("android-cache", _("Android önbellek klasörleri"), "android", SAFE,
         _("Android SDK ve emülatör geçici dosyaları."),
         windows=["{home}/.android/cache", "{home}/.android/build-cache", "{android_sdk}/.temp"],
         macos=["{home}/.android/cache", "{home}/.android/build-cache"],
         linux=["{home}/.android/cache", "{home}/.android/build-cache"]),
    Rule("android-studio", _("Android Studio önbellek ve logları"), "android", SAFE,
         _("Android Studio'nun index/cache/log klasörleri. Açılışta yeniden oluşturulur."),
         windows=["{local}/Google/AndroidStudio*/caches", "{local}/Google/AndroidStudio*/log",
                  "{local}/Google/AndroidStudio*/tmp"],
         macos=["{home}/Library/Caches/Google/AndroidStudio*", "{home}/Library/Logs/Google/AndroidStudio*"],
         linux=["{local}/Google/AndroidStudio*"], process_hint="studio64"),
    Rule("android-studio-old", _("Eski Android Studio sürüm verileri"), "android", CAUTION,
         _("Güncelleme sonrası kalan eski sürüm klasörleri. Her sürüm ayrı listelenir; "
         "güncel sürümünü silme."),
         windows=["{local}/Google"], macos=["{home}/Library/Application Support/Google"],
         linux=["{local}/Google"], itemize="children",
         child_glob=["AndroidStudio*"], mark_latest=True),
    Rule("xcode-derived", "Xcode DerivedData", "android", SAFE,
         _("Xcode derleme çıktıları. Sonraki derlemede yeniden oluşur."),
         macos=["{home}/Library/Developer/Xcode/DerivedData"]),
    Rule("ios-simulators", _("iOS simülatör cihazları"), "android", RISKY,
         _("iOS simülatör cihaz verileri. 'xcrun simctl delete unavailable' de kullanılabilir."),
         macos=["{home}/Library/Developer/CoreSimulator/Devices"], itemize="children"),
    Rule("ios-device-support", "iOS DeviceSupport", "android", SAFE,
         _("Bağlanan iPhone sürümleri için sembol dosyaları. Gerekirse yeniden oluşur."),
         macos=["{home}/Library/Developer/Xcode/iOS DeviceSupport"], itemize="children"),

    # ---------------------------------------------------------------- ide
    Rule("vscode", _("VS Code önbellekleri"), "ide", SAFE,
         _("VS Code cache, log ve indirilmiş eklenti paketleri. Ayarlar ve eklentiler kalır."),
         windows=["{roaming}/Code/Cache", "{roaming}/Code/CachedData", "{roaming}/Code/Code Cache",
                  "{roaming}/Code/GPUCache", "{roaming}/Code/CachedExtensionVSIXs",
                  "{roaming}/Code/logs", "{roaming}/Code/Service Worker/CacheStorage"],
         macos=["{roaming}/Code/Cache", "{roaming}/Code/CachedData", "{roaming}/Code/CachedExtensionVSIXs",
                "{roaming}/Code/logs"],
         linux=["{roaming}/Code/Cache", "{roaming}/Code/CachedData", "{roaming}/Code/CachedExtensionVSIXs",
                "{roaming}/Code/logs"], process_hint="Code"),
    Rule("vscode-workspaces", _("VS Code çalışma alanı verileri"), "ide", CAUTION,
         _("Açtığın her klasör için tutulan durum (açık sekmeler, geçmiş). Silinmiş "
         "projelerinkiler burada birikir."),
         windows=["{roaming}/Code/User/workspaceStorage"],
         macos=["{roaming}/Code/User/workspaceStorage"],
         linux=["{roaming}/Code/User/workspaceStorage"], process_hint="Code"),
    Rule("cursor", _("Cursor önbellekleri"), "ide", SAFE, _("Cursor editör cache ve logları."),
         windows=["{roaming}/Cursor/Cache", "{roaming}/Cursor/CachedData", "{roaming}/Cursor/Code Cache",
                  "{roaming}/Cursor/CachedExtensionVSIXs", "{roaming}/Cursor/logs"],
         macos=["{roaming}/Cursor/Cache", "{roaming}/Cursor/CachedData", "{roaming}/Cursor/logs"],
         linux=["{roaming}/Cursor/Cache", "{roaming}/Cursor/CachedData", "{roaming}/Cursor/logs"],
         process_hint="Cursor"),
    Rule("jetbrains", _("JetBrains önbellekleri"), "ide", SAFE,
         _("IntelliJ, PyCharm, WebStorm, Rider vb. index ve cache klasörleri. "
         "Açılışta yeniden indekslenir."),
         windows=["{local}/JetBrains/*/caches", "{local}/JetBrains/*/index", "{local}/JetBrains/*/log",
                  "{local}/JetBrains/*/tmp"],
         macos=["{home}/Library/Caches/JetBrains/*", "{home}/Library/Logs/JetBrains/*"],
         linux=["{local}/JetBrains/*"]),
    Rule("jetbrains-old", _("JetBrains sürüm klasörleri"), "ide", CAUTION,
         _("Her IDE sürümü ayrı listelenir. Güncelleme sonrası eski sürümler kalır; "
         "kullandığın güncel sürümü silme."),
         windows=["{local}/JetBrains"], macos=["{home}/Library/Caches/JetBrains"],
         linux=["{local}/JetBrains"], itemize="children",
         child_glob=["IntelliJIdea*", "IdeaIC*", "PyCharm*", "WebStorm*", "Rider*", "CLion*", "GoLand*", "PhpStorm*", "DataGrip*", "RubyMine*", "RustRover*", "Fleet*"], mark_latest=True),
    Rule("vs", _("Visual Studio önbellekleri"), "ide", SAFE,
         _("Visual Studio bileşen ve dosya önbellekleri."),
         windows=["{local}/Microsoft/VisualStudio/*/ComponentModelCache",
                  "{local}/Microsoft/VisualStudio/*/Designer/ShadowCache",
                  "{local}/Microsoft/VSApplicationInsights", "{local}/Microsoft/VisualStudio Services/*/Cache"],
         process_hint="devenv"),
    Rule("unity", _("Unity önbellekleri"), "ide", SAFE,
         _("Unity paket ve GI önbellekleri."),
         windows=["{local}/Unity/cache", "{roaming}/Unity/Asset Store-5.x"],
         macos=["{home}/Library/Unity/cache", "{home}/Library/Caches/com.unity3d.UnityEditor"]),

    # -------------------------------------------------------------- tools
    Rule("playwright", _("Playwright tarayıcıları"), "tools", CAUTION,
         _("Playwright'ın indirdiği Chromium/Firefox/WebKit sürümleri. Her sürüm ayrı listelenir."),
         windows=["{local}/ms-playwright"], macos=["{local}/ms-playwright"],
         linux=["{local}/ms-playwright"], itemize="children"),
    Rule("puppeteer", _("Puppeteer tarayıcıları"), "tools", CAUTION,
         _("Puppeteer'ın indirdiği Chrome sürümleri."),
         windows=["{home}/.cache/puppeteer"], macos=["{home}/.cache/puppeteer"],
         linux=["{home}/.cache/puppeteer"]),
    Rule("cypress", _("Cypress ikili dosyaları"), "tools", CAUTION,
         _("Cypress sürümleri. Her sürüm ayrı listelenir."),
         windows=["{local}/Cypress/Cache"], macos=["{local}/Cypress"], linux=["{local}/Cypress"],
         itemize="children", mark_latest=True),
    Rule("electron", _("Electron önbellekleri"), "tools", SAFE,
         _("Electron ve electron-builder indirme önbellekleri."),
         windows=["{local}/electron/Cache", "{local}/electron-builder/Cache"],
         macos=["{local}/electron", "{local}/electron-builder"],
         linux=["{local}/electron", "{local}/electron-builder"]),
    Rule("node-gyp", _("node-gyp başlık dosyaları"), "tools", SAFE,
         _("Native Node modülleri için indirilen başlık dosyaları."),
         windows=["{local}/node-gyp/Cache"], macos=["{local}/node-gyp"], linux=["{local}/node-gyp"]),
    Rule("huggingface", _("Hugging Face modelleri"), "tools", RISKY,
         _("İndirilmiş AI modelleri ve veri setleri. Çok büyük olabilir; yeniden "
         "indirmek uzun sürer."),
         windows=["{home}/.cache/huggingface/hub/models--*", "{home}/.cache/huggingface/hub/datasets--*"],
         macos=["{home}/.cache/huggingface/hub/models--*", "{home}/.cache/huggingface/hub/datasets--*"],
         linux=["{home}/.cache/huggingface/hub/models--*", "{home}/.cache/huggingface/hub/datasets--*"], itemize="match"),
    Rule("torch", _("PyTorch model önbelleği"), "tools", CAUTION, _("torch.hub ile indirilen modeller."),
         windows=["{home}/.cache/torch"], macos=["{home}/.cache/torch"], linux=["{home}/.cache/torch"]),
    Rule("ollama", _("Ollama modelleri"), "tools", RISKY,
         _("Yerel LLM modelleri. Silmek yerine 'ollama rm <model>' tercih edilebilir."),
         windows=["{home}/.ollama/models"], macos=["{home}/.ollama/models"],
         linux=["{home}/.ollama/models"]),

    # --------------------------------------------------------------- apps
    Rule("chrome", _("Google Chrome önbelleği"), "apps", SAFE,
         _("Tüm profillerin sayfa önbelleği. Şifreler, geçmiş ve çerezler silinmez."),
         windows=["{local}/Google/Chrome/User Data/*/Cache", "{local}/Google/Chrome/User Data/*/Code Cache",
                  "{local}/Google/Chrome/User Data/*/GPUCache", "{local}/Google/Chrome/User Data/*/Service Worker/CacheStorage"],
         macos=["{home}/Library/Caches/Google/Chrome"], linux=["{local}/google-chrome"],
         process_hint="chrome"),
    Rule("edge", _("Microsoft Edge önbelleği"), "apps", SAFE,
         _("Tüm profillerin sayfa önbelleği. Şifreler, geçmiş ve çerezler silinmez."),
         windows=["{local}/Microsoft/Edge/User Data/*/Cache", "{local}/Microsoft/Edge/User Data/*/Code Cache",
                  "{local}/Microsoft/Edge/User Data/*/GPUCache", "{local}/Microsoft/Edge/User Data/*/Service Worker/CacheStorage"],
         macos=["{home}/Library/Caches/Microsoft Edge"], process_hint="msedge"),
    Rule("brave", _("Brave önbelleği"), "apps", SAFE, _("Brave tarayıcı sayfa önbelleği."),
         windows=["{local}/BraveSoftware/Brave-Browser/User Data/*/Cache",
                  "{local}/BraveSoftware/Brave-Browser/User Data/*/Code Cache"],
         macos=["{home}/Library/Caches/BraveSoftware"], process_hint="brave"),
    Rule("chat-apps", _("Discord, Slack, Teams, Spotify önbellekleri"), "apps", SAFE,
         _("Sohbet ve müzik uygulamalarının önbellekleri. Mesajlar sunucuda durur."),
         windows=["{roaming}/discord/Cache", "{roaming}/discord/Code Cache",
                  "{roaming}/Slack/Cache", "{roaming}/Slack/Code Cache", "{roaming}/Slack/Service Worker/CacheStorage",
                  "{roaming}/Microsoft/Teams/Cache", "{local}/Spotify/Data", "{roaming}/Telegram Desktop/tdata/user_data"],
         macos=["{roaming}/discord/Cache", "{roaming}/Slack/Cache", "{home}/Library/Caches/com.spotify.client"]),

    # ------------------------------------------------------------- system
    Rule("user-temp", _("Kullanıcı geçici dosyaları (Temp)"), "system", SAFE,
         _("Programların bıraktığı geçici dosyalar. Son 24 saatte değişenler ve "
         "kullanımdaki dosyalar atlanır."),
         windows=["{temp}"], macos=[], linux=["/tmp"], contents_only=True, min_age_hours=24),
    Rule("win-temp", "Windows Temp", "system", SAFE,
         _("Windows geçici klasörü. Bazı dosyalar için yönetici izni gerekir; "
         "erişilemeyenler atlanır."),
         windows=["{windir}/Temp"], contents_only=True, min_age_hours=24),
    Rule("crashdumps", _("Çökme dökümleri ve hata raporları"), "system", SAFE,
         _("Program çökme dökümleri ve Windows hata raporları."),
         windows=["{local}/CrashDumps", "{local}/Microsoft/Windows/WER/ReportArchive",
                  "{local}/Microsoft/Windows/WER/ReportQueue", "{local}/D3DSCache"],
         macos=["{home}/Library/Logs/DiagnosticReports"]),
]

RULES_BY_ID = {r.id: r for r in RULES}

# Docker is handled with its own CLI, not by deleting files.
DOCKER_RULE = Rule(
    "docker", _("Docker: kullanılmayan imaj, konteyner ve build cache"), "docker", CAUTION,
    _("'docker system prune -a' çalıştırır: durmuş konteynerler, kullanılmayan "
    "imajlar, ağlar ve build önbelleği silinir. Volume'lara dokunulmaz."),
)
