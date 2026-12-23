# Titan Matic — Tactical Neural Matrix

## मास्टर ब्लूप्रिंट और सुरक्षित हैंडऑफ़

**Android ARM64 · Python/Kivy · Buildozer · GitHub Actions**  
**Package ID:** `org.tdn.tacticalneuralmatrix`  
**स्थिति:** repository unavailable; यह additive handoff package है, source-repository patch नहीं।  
**निर्माण तिथि:** 23 दिसंबर 2026

## उद्देश्य और बदलाव की सीमा

इस पैकेज का लक्ष्य Titan Matic को मोबाइल पर प्रोफेशनल ट्रेडिंग टर्मिनल जैसा UI देने के लिए लागू करने योग्य, स्पष्ट और जाँचने योग्य विनिर्देश देना है। मूल repository इस कार्यक्षेत्र में उपलब्ध नहीं थी। इसलिए `main.py`, बताए गए 28 मॉड्यूल, `.github/workflows/build.yml` और `buildozer.spec` को न पढ़ा, न बदला, न हटाया गया।

दिए गए Python मॉड्यूल स्वतंत्र, dependency-light, additive integration seams हैं। ये मौजूदा ऐप में स्वयं import नहीं किए गए हैं। इन्हें किसी app entry point में जोड़ने से पहले Claude को वास्तविक repository की import शैली, Python/Kivy version, module naming और test setup जाँचना होगा।

इस पैकेज में `theme.py`, `connector_contract.py`, `risk_rules.py`, `RISK_RULES.json`, `UI_SPEC.md`, `CONNECTOR_CONTRACT.md` और Claude निर्देश शामिल हैं। PDF इसी blueprint का पाठ्य संस्करण है।

## सुरक्षा और उत्पाद नियम

| नियम | लागू व्यवहार |
|---|---|
| डिफ़ॉल्ट बाज़ार स्थिति | `OFFLINE / NO LIVE DATA`; live quote या candle न दिखाएँ। |
| अनुपलब्ध/पुराना डेटा | चार्ट खाली रखें, health स्थिति स्पष्ट दिखाएँ, संकेत/निर्णय `WAIT / NO-ACTION` हों। |
| डेटा का स्रोत | हर snapshot के साथ adapter/provider, timestamp, market, symbol और timeframe दें। |
| कृत्रिम डेटा | production UI में fake prices, fake candles या नकली health-green स्थिति निषिद्ध। |
| ट्रेड निष्पादन | इस handoff में order-send API नहीं है। कोई auto-trade नहीं। |
| मैनुअल पुष्टि | हर भविष्य के execution flow में अलग, स्पष्ट, per-action manual confirmation आवश्यक; यह अनुमति जोखिम सीमा को bypass नहीं करती। |
| मूल सुविधाएँ | `ANALYST`, `RISK`, `CHALLENGER`, Discipline Guard, LEARN, TECH और voice को हटाना/बदलना निषिद्ध। |
| शून्य-removal | patch केवल नए files और संकीर्ण additive imports/call sites तक सीमित हो; किसी मौजूदा function/class/feature को मिटाना या नाम बदलना नहीं। |
| build configuration | `.github/workflows/build.yml` और `buildozer.spec` अपरिवर्तित रखें, जब तक उपयोगकर्ता अलग से अनुमति न दे। |
| secrets | `.env`, API keys, tokens या credential defaults न जोड़ें। provider settings secrets-free रहें। |

## लक्ष्य UI संरचना

1. **ऊपरी बाज़ार HUD:** instrument/symbol, market category, timeframe, spread और session label। किसी भी unavailable value को `—`/`OFFLINE` दिखाएँ; अनुमान न लगाएँ।
2. **मुख्य chart card:** dark canvas, candlesticks, volume वैकल्पिक, pinch zoom/drag pan, touch/drag crosshair, OHLC tooltip, zone tap highlight और layer/timeframe toggle। Non-selected candles लगभग 0.25 opacity पर जाएँ; selected candle स्पष्ट और पठनीय रहे।
3. **एक्शन बार:** सभी बटन कम-से-कम 48dp ऊँचे/चौड़े touch target रखें। Normal, active, pressed और disabled के चारों states अलग हों। Disabled अवस्था केवल रंग से नहीं, interaction और accessibility state से भी व्यक्त हो।
4. **voice panel:** Mic/Listen, Mute/Speak, Stop और Copy Last Output। मौजूदा voice कार्यप्रवाह/handlers को बदलने के बजाय उन्हीं के documented entry points से जोड़ें।
5. **health/status panel:** market connector, voice, cache और analysis subsystem की अलग स्थिति। `CONNECTED` को `LIVE` न मानें; source और last-update समय साथ दिखाएँ।
6. **TECH/pattern layer:** pattern और momentum observations केवल उपलब्ध, समय-वैध candle data से निकलें। हर observation पर symbol, timeframe, source timestamp और confidence/quality metadata दें। ये trade signal या guarantee नहीं हैं।

रंग tokens, typography, interaction sizes, accessibility और screen acceptance checks [`UI_SPEC.md`](UI_SPEC.md) में हैं।

## पैटर्न कवरेज सूची

चार्ट पैटर्न: breakout, fakeout, ascending triangle, descending triangle, symmetrical triangle, rising wedge, falling wedge, channel, double top, double bottom, head and shoulders, inverse head and shoulders, support/resistance और liquidity zones।

कैंडल पैटर्न: doji, bullish engulfing, bearish engulfing, hammer, shooting star, pin bar, marubozu, inside bar, morning star और evening star।

अन्य TECH अवलोकन: market momentum, trend/volatility context और risk-rule status। Pattern matcher को versioned, testable module के रूप में जोड़ें। Pattern पहचान के लिए आवश्यक candles/market session न हों तो result `INSUFFICIENT_DATA`/`WAIT` हो; fabricated completion नहीं।

## Connector/Adapter संरचना

Provider-neutral contract को Forex, Indian Market (NSE, BSE और indices), Crypto तथा broker/trading-platform adapters के लिए विस्तार योग्य रखें। Instrument symbol normalization, market calendar, timezone, tick size, lot size और data entitlements provider-specific adapter में रहें। UI और risk code किसी एक vendor SDK पर निर्भर न हों।

हर adapter को stable `provider_id`, supported market/capability metadata, health report और explicit snapshot state देना है। Health states में `NOT_CONFIGURED`, `OFFLINE`, `CONNECTING`, `HEALTHY`, `DEGRADED`, `STALE` और `ERROR` शामिल हैं। Status/health पढ़ना order placement नहीं है। इस संस्करण का offline adapter कोई candles/quotes नहीं लौटाता।

Broker execution को अलग, भविष्य का gated interface माना जाए। यह deliverable किसी order method को परिभाषित या call नहीं करता। किसी भी भविष्य के execution से पहले explicit user confirmation, risk evaluation, idempotency और auditable result आवश्यक होंगे।

पूरी data contract और adapter acceptance सूची [`CONNECTOR_CONTRACT.md`](CONNECTOR_CONTRACT.md) में है।

## Risk guard

`RISK_RULES.json` को machine-readable source of truth रखें और `risk_rules.py` उसी के documented defaults लागू करता है: प्रति trade equity का अधिकतम 1%, session-start equity पर daily realized + proposed loss का अधिकतम 3%, और loss के बाद 30 मिनट cooldown। Offline/no-live-data, missing manual confirmation, invalid/non-finite values, exceeded cap या active cooldown पर परिणाम `WAIT / NO-ACTION` है।

Risk approval का अर्थ trade recommendation या execution authorization नहीं है। Python module केवल calculation/readiness result देता है; वह broker call नहीं कर सकता। लागू ऐप में rule changes version-control/review से हों और JSON/runtime drift test से पकड़ा जाए।

## सुझाया गया सुरक्षित कार्यान्वयन क्रम

1. Claude वास्तविक repository का path सत्यापित करे। बदलाव से पहले `git status`, branch, file inventory, `main.py` line count और module/import inventory रिकॉर्ड करे। User files/स्थानीय परिवर्तन को overwrite न करे।
2. Existing architecture की read-only समीक्षा करे। तीन agents, Discipline Guard, LEARN, TECH, voice, current navigation, Kivy version, Buildozer requirements और tests का map बनाए।
3. इस handoff के modules की import compatibility जाँचे। पहले isolated unit tests चलाए; existing app में कोई call-site अभी न बदले।
4. मौजूदा visual conventions से मेल खाते हुए screen को छोटे additive Kivy widgets में लागू करे। नए files से शुरुआत करे; `main.py` में केवल आवश्यक न्यूनतम additive registration/integration, review योग्य diff के बाद।
5. Connector health और no-live states को पहले UI में जोड़े। Offline mode में chart placeholder, `WAIT / NO-ACTION` और disabled execution controls सुनिश्चित करे।
6. Voice panel को मौजूदा handlers से जोड़े; नए guessed `command_daemon.py` या `gemini_brain.py` API न गढ़े। वास्तविक public function/handler न मिलने पर Claude integration रोककर exact interface पूछे।
7. Existing tests, नए unit/UI tests, Android ARM64 Buildozer build और workflow checks चलाए। `.github/workflows/build.yml`/`buildozer.spec` में बदलाव न करे। यदि मौजूदा configuration से build नहीं हो सकता तो कारण बताए; चुपचाप config edit न करे।
8. Final diff में यह सत्यापित करे कि हटाई/rename की गई existing files/functions/classes की संख्या शून्य है और protected feature inventory पहले/बाद समान है।

## स्वीकृति मानदंड

- UI colors ठीक `#0b0e14` background और `#121722` panel पर आधारित हों; thin borders और high-contrast active selection स्पष्ट हो।
- मुख्य HUD symbol/timeframe/spread/session दिखाए; unknown values साफ-साफ unknown हों।
- crosshair drag/touch से चले, OHLC tooltip सही candle से जुड़ा हो और tap-selected zone highlight हो।
- candle layer तथा timeframe toggle touchable और screen reader-संगत हों। गैर-चयनित candles का target alpha लगभग 0.25 हो।
- हर interactive control का कम-से-कम 48dp hit target और चार button states हों।
- चारों voice actions मौजूद हों और पुराने voice backend से जुड़े हों, अनुमानित API से नहीं।
- Forex, NSE/BSE/index, crypto और generic broker adapter categories के लिए health UI extensible हो। Unconfigured providers पर `OFFLINE / NO LIVE DATA` स्पष्ट हो।
- सूचीबद्ध सभी chart/candle patterns TECH registry/spec में मौजूद हों; अपर्याप्त data पर false positive के बजाय WAIT/insufficient-data हो।
- Risk limits के boundaries और cooldown tests पास हों। कोई path अपने-आप order submit न कर सके।
- मूल 3 agents, Discipline Guard, LEARN, TECH और voice intact रहें; 28 मॉड्यूल/`main.py` पर accidental replacement न हो।
- Build workflow/spec में कोई diff न हो; `.env`, key, secret या `(1)` duplicate न हो।

## वर्तमान डिलीवरी सीमा

यह handoff अपने अलग folder में बनाया गया है। कोई GitHub repository clone या edit नहीं हुई। इसलिए इस कार्य के लिए repository-level integration/build pass का दावा नहीं है। Claude का अगला कदम source repository उपलब्ध होने पर ही integration करना है।