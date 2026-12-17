# Security policy

- API keys (OpenAI, ElevenLabs, Kite, Upstox, OANDA) are **never** stored in the code or in this repository.
  On the phone they are kept only in the app's private storage (CONFIG screen).
- `.env` is for desktop testing only and is ignored by git. Only `.env.example` (empty values) is committed.
- The PIN is stored as a salted hash. 3 wrong tries lock the app for 60 seconds. DISARM re-locks LIVE.
- The kill switch can be re-armed only with the ARM button, never by voice.
- Never paste API keys into GitHub issues, screenshots or chats. If you did, revoke and regenerate them in the
  provider's portal right away.

## Reporting a vulnerability
Please do not open a public issue. Use GitHub's private "Report a vulnerability" button
(Security tab, Advisories) on this repository.

---

# सुरक्षा नियम (Hindi)

- API key कभी कोड या GitHub में न डालें। फ़ोन में वे सिर्फ़ ऐप की निजी जगह में रहती हैं।
- चैट, स्क्रीनशॉट या issue में key चिपका दी हो तो उसे तुरंत revoke करके नई बनाइए।
