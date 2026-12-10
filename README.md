<div align="center">
  <img src="assets/logo.png" width="120" alt="HD Recovery" />
  <h1>HD Recovery</h1>
  <p><strong>استرجاع وتشخيص آيفون على ويندوز</strong></p>
  <p>مجاني · ويندوز 10/11 نسخة 64 بت</p>
</div>

## إيه هي HD Recovery؟

أداة ويندوز محلية للآيفون اللي بيقف على وضع الريكافري بعد تحديث فشل بسبب امتلاء المساحة (خطأ `-100` أو `install_splat`). بتحسب حجم `Cryptex1,SystemOS` من جديد وتعيد تشغيل التحديث من غير ما تمسح الجهاز، عشان iOS يفضّي مساحة لوحده ويكمّل التحديث.

جنب ده، الأداة بتقرا لوجات الاستعادة بتاعة آيفون و3uTools وتطلع ملاحظات لكل خطأ على حدة، وفيها محلل بانيك، وإدارة IPSW، وباكاب مشفّر للأجهزة اللي تقدر تقرا منها، وسجل عمليات محلي.

> **البيانات مش مضمونة.** التحديث بيكتب على الجهاز، وiOS ممكن يمسح كاشات وصور وإيميلات وتطبيقات وهو بيفضّي مساحة. الأداة مش بتتخطى الباسكود ولا Activation Lock ولا توقيع آبل. خد باكاب قبل أي خطوة، ولو البيانات ملهاش نسخة تانية راجع متخصص الأول.

## المتطلبات

- ويندوز 10 أو 11، نسخة 64 بت.
- Microsoft Edge WebView2 Runtime.
- درايفرات Apple Mobile Device (بتيجي مع iTunes أو تطبيق Apple Devices).
- إنترنت أول مرة، عشان تجهّز محرك الاستعادة وتنزّل الـIPSW.
- ملف IPSW موقّع من آبل، بنفس موديل الجهاز ونسخة iOS اللي فشلت أو أحدث.

## التشغيل من الكود

دوس دبل كليك على `START.cmd`، أو:

```powershell
py -m pip install -r requirements.txt
py app.py
```

`requirements.txt` فيه `pywebview` بس. محرك الاستعادة بيتجهز من جوه البرنامج نفسه على ويندوز، والتفاصيل في [BUILDING.md](BUILDING.md).

## بناء نسخة exe

```powershell
BUILD_EXE.cmd
```

بيعمل بيئة `.build-venv`، ينزّل `pyinstaller` و`pywebview`، يشغّل الاختبارات، ويطلع `dist\HDRecovery.exe` (ملف واحد، من غير كونسول).

## بناء ملف التثبيت

```powershell
BUILD_SETUP.cmd
```

بينده `BUILD_EXE.cmd` الأول، وبعدين يبني بـ Inno Setup 6 من `HDRecovery.iss` ويطلع `release\HDRecovery_Setup.exe` مع `release\SHA256SUMS.txt`. لو Inno Setup مش متسطّب، السكريبت بينزّله من winget.

## الرخصة والأصل

الأداة دي مبنية على مشروع SRecovery بتاع SalmanTSP، والكود الأصلي مرخّص MIT.

ملفات المشروع الأصلي تحت رخصة [MIT](LICENSE) بحقوق 2026 SalmanTSP، والمكتبات والباتشات والفرموير بتحتفظ بشروطها — التفاصيل في [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). طريقة Cryptex الأصلية والباتش من [Senne / 3SENN](https://github.com/3SENN/iphone-stuck-in-recovery-full-storage)، ومحرك الاستعادة من [libimobiledevice](https://github.com/libimobiledevice/idevicerestore).
