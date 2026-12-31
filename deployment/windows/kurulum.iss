; Aile Bütçesi Windows kurulum programı (Inno Setup 6).
; Önce:  python deployment\windows\paketle.py
; Sonra: ISCC /DSurum=x.y.z /DKaynak=...\dist\windows\AileButcesi /O...\dist deployment\windows\kurulum.iss
; Yönetici izni istemez; yalnız kuran kullanıcıya kurulur. Kayıtlar %LOCALAPPDATA%\AileButcesi içindedir
; ve güncellemede de kaldırmada da silinmez.

#ifndef Surum
  #error Surum verilmeli: /DSurum=x.y.z
#endif
#ifndef Kaynak
  #error Kaynak verilmeli: /DKaynak=paket klasoru
#endif

; Tek tırnaklı dizge: ""...""; [Icons] ve [Run] içinde bir tırnak demektir.
#define Calistir '-I -B -X utf8 ""{app}\baslat.py""'

[Setup]
AppId={{7C1E9B4A-52D3-4F8E-9A16-3B0D6E2F8C71}
AppName=Aile Bütçesi
AppVersion={#Surum}
AppPublisher=Aile Bütçesi
AppPublisherURL=https://github.com/trkenankement/aile-butcesi
DefaultDirName={localappdata}\Programs\AileButcesi
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=aile-butcesi-{#Surum}-windows-kurulum
SetupIconFile={#Kaynak}\simge.ico
UninstallDisplayIcon={app}\simge.ico
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=no

[Languages]
Name: "turkce"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol koy"
Name: "evagi"; Description: "Telefondan ve evdeki diğer bilgisayarlardan da açılsın (ev ağı)"; Flags: unchecked
Name: "acilista"; Description: "Bilgisayar açılınca kendiliğinden başlasın"; Flags: unchecked

[InstallDelete]
; Güncellemede eski sürümün dosyaları kalmasın.
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\python"
; İşareti kaldırılan seçeneğin eski kısayolu da kalmasın; seçilenler [Icons] ile yeniden kurulur.
Type: files; Name: "{userstartup}\Aile Bütçesi.lnk"
Type: files; Name: "{autodesktop}\Aile Bütçesi.lnk"

[Files]
Source: "{#Kaynak}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Aile Bütçesi"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir}"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"; Tasks: not evagi
Name: "{autoprograms}\Aile Bütçesi"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir} --ag"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"; Tasks: evagi
Name: "{autodesktop}\Aile Bütçesi"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir}"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"; Tasks: masaustu and not evagi
Name: "{autodesktop}\Aile Bütçesi"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir} --ag"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"; Tasks: masaustu and evagi
Name: "{userstartup}\Aile Bütçesi"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir} --tarayicisiz"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"; Flags: runminimized; Tasks: acilista and not evagi
Name: "{userstartup}\Aile Bütçesi"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir} --ag --tarayicisiz"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"; Flags: runminimized; Tasks: acilista and evagi
Name: "{autoprograms}\Aile Bütçesi - yönetici şifresini sıfırla"; Filename: "{app}\python\python.exe"; Parameters: "{#Calistir} --yonetici-sifirla"; WorkingDir: "{app}"; IconFilename: "{app}\simge.ico"

[Run]
Filename: "{app}\python\python.exe"; Parameters: "{#Calistir}"; WorkingDir: "{app}"; Description: "Aile Bütçesi'ni şimdi aç"; Flags: postinstall nowait skipifsilent; Tasks: not evagi
Filename: "{app}\python\python.exe"; Parameters: "{#Calistir} --ag"; WorkingDir: "{app}"; Description: "Aile Bütçesi'ni şimdi aç"; Flags: postinstall nowait skipifsilent; Tasks: evagi

[Code]
// Açık olan Aile Bütçesi dosyaları kilitler. Yalnız bu kurulum klasöründen çalışan python durdurulur;
// bilgisayardaki başka Python programlarına dokunulmaz.
procedure UygulamayiDurdur;
var
  Klasor, Komut: String;
  Sonuc: Integer;
begin
  Klasor := ExpandConstant('{app}') + '\python\';
  StringChangeEx(Klasor, '''', '''''', True);
  Komut := '-NoProfile -Command "Get-Process python,pythonw -ErrorAction SilentlyContinue | ' +
           'Where-Object { $_.Path -and $_.Path.StartsWith(''' + Klasor + ''', [StringComparison]::OrdinalIgnoreCase) } | ' +
           'Stop-Process -Force -PassThru | Wait-Process -Timeout 15"';
  Exec('powershell.exe', Komut, '', SW_HIDE, ewWaitUntilTerminated, Sonuc);
end;

// Windows kabuğu kısayolu kısa süreliğine açık tutabilir. Seçilmeyen
// görev için yalnız bu programın ilgili kısayolunu sil, sonucu doğrula.
// Dosya kalırsa başarılı kurulum bildirme; kayıt ve diğer kısayollara dokunma.
function SecilmeyenKisayoluSil(const Gorev, Dosya: String): Boolean;
var
  Deneme: Integer;
begin
  Result := True;
  if WizardIsTaskSelected(Gorev) then
    Exit;
  for Deneme := 1 to 20 do
  begin
    if not FileExists(Dosya) then
      Exit;
    DeleteFile(Dosya);
    if not FileExists(Dosya) then
      Exit;
    Log('Kısayol silinemedi, deneme ' + IntToStr(Deneme) + ': ' + Dosya);
    if Deneme < 20 then
      Sleep(250);
  end;
  Result := False;
end;

function SecilmeyenKisayollariTemizle: String;
begin
  Result := '';
  if not SecilmeyenKisayoluSil('masaustu', ExpandConstant('{autodesktop}\Aile Bütçesi.lnk')) then
    Result := 'Masaüstü kısayolu kaldırılamadı. Kısayolu kullanan programı kapatıp yeniden deneyin.'
  else if not SecilmeyenKisayoluSil('acilista', ExpandConstant('{userstartup}\Aile Bütçesi.lnk')) then
    Result := 'Başlangıç kısayolu kaldırılamadı. Kısayolu kullanan programı kapatıp yeniden deneyin.';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  UygulamayiDurdur;
  Result := SecilmeyenKisayollariTemizle;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Hata: String;
begin
  if CurStep = ssPostInstall then
  begin
    // [InstallDelete] ve [Icons] tamamlandı; son koşulu tekrar doğrula.
    Hata := SecilmeyenKisayollariTemizle;
    if Hata <> '' then
      RaiseException(Hata);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    UygulamayiDurdur;
end;
