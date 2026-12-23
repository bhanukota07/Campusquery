/**
 * Pure UI helpers for verification classification, localization copy, and judge demo examples.
 */

export function getVerificationMeta(status) {
  const map = {
    admin_verified: {
      label: "Admin verified answer",
      tone: "verified",
    },
    official_page_claim: {
      label: "Official website claim — verify if critical",
      tone: "verified",
    },
    official_page_claim_with_revision_warning: {
      label: "Official claim — subject to revision",
      tone: "caution",
    },
    official_page_claim_verify_terms: {
      label: "Official claim — check applicable terms",
      tone: "caution",
    },
    official_page_claim_verify_current: {
      label: "Current status needs confirmation",
      tone: "caution",
    },
    official_page_claim_caution: {
      label: "Official claim — use caution",
      tone: "caution",
    },
    not_verified_or_dynamic: {
      label: "Unverified or dynamic — confirm with college",
      tone: "unverified",
    },
    document_match: {
      label: "Grounded in uploaded PDF — inspect source",
      tone: "verified",
    },
    unknown: {
      label: "Insufficient verified evidence",
      tone: "unverified",
    },
  };

  return map[status] || map.unknown;
}

export const JUDGE_DEMO_EXAMPLES = [
  {
    id: "en-retrieval",
    badge: "English Retrieval",
    question: "When is the last date to pay semester tuition fees?",
    hint: "Tests English semantic search & grounded answer",
  },
  {
    id: "te-retrieval",
    badge: "తెలుగు Retrieval",
    question: "కళాశాల ఫీజు చెల్లించడానికి చివరి తేదీ ఎప్పుడు?",
    hint: "Tests Telugu script query & Telugu response",
  },
  {
    id: "tenglish-retrieval",
    badge: "Tenglish Retrieval",
    question: "Hostel fee entha?",
    hint: "Tests mixed Telugu-English transliteration",
  },
  {
    id: "pdf-citation",
    badge: "PDF & Docs",
    question: "What documents are required for admission?",
    hint: "Tests knowledge retrieval & source citations",
  },
  {
    id: "unverified-handling",
    badge: "Caution Handling",
    question: "What is the hostel fee?",
    hint: "Tests transparent unverified-info handling",
  },
  {
    id: "unanswered-logging",
    badge: "Fallback & Logging",
    question: "What is the weather on campus today?",
    hint: "Tests zero-hallucination fallback + admin logging",
  },
];

export const UI_COPY = {
  English: {
    headerTitle: "Student Help Desk",
    welcomeTitle: "Ask CampusQuery anything about college",
    welcomeSubtitle:
      "Multilingual AI assistant grounded in official college FAQs, circulars, and PDFs. Every answer includes verifiable sources or a transparent fallback.",
    demoTitle: "Try these examples",
    demoSubtitle: "Click any prompt to test live multilingual retrieval, citations, and fallback behavior.",
    featuresTitle: "Platform Capabilities",
    placeholder: "Ask in English, తెలుగు, or Tenglish...",
    send: "Send",
    sending: "Sending...",
    thinking: "Searching verified campus sources...",
    footerNote: "Grounded in official college FAQs & uploaded PDFs · Never fabricates answers",
  },
  తెలుగు: {
    headerTitle: "విద్యార్థి సహాయ కేంద్రం",
    welcomeTitle: "కళాశాల గురించి ఏదైనా అడగండి",
    welcomeSubtitle:
      "అధికారిక కళాశాల FAQలు మరియు PDFల ఆధారంగా పనిచేసే బహుభాషా AI సహాయకుడు. ప్రతి సమాధానంలో సోర్స్ వివరాలు ఉంటాయి.",
    demoTitle: "ఈ ఉదాహరణలను ప్రయత్నించండి",
    demoSubtitle: "లైవ్ బహుభాషా శోధన మరియు సోర్స్ వివరాలను పరీక్షించడానికి క్లిక్ చేయండి.",
    featuresTitle: "ప్రధాన ఫీచర్లు",
    placeholder: "English, తెలుగు, లేదా Tenglish లో ప్రశ్న అడగండి...",
    send: "పంపండి",
    sending: "పంపుతోంది...",
    thinking: "ధృవీకరించబడిన కళాశాల సమాచారాన్ని వెతుకుతోంది...",
    footerNote: "అధికారిక కళాశాల పత్రాలపై ఆధారితం · తప్పుడు సమాచారం ఇవ్వదు",
  },
  Tenglish: {
    headerTitle: "Student Help Desk (Tenglish)",
    welcomeTitle: "College gurinchi edaina adagandi",
    welcomeSubtitle:
      "Official college FAQs mariyu uploaded PDFs base chesukoni pani chese multilingual AI assistant. Prathi answer ki source citation untundi.",
    demoTitle: "Ee examples try cheyandi",
    demoSubtitle: "Live English, Telugu, Tenglish retrieval test cheyadaniki click cheyandi.",
    featuresTitle: "Platform Capabilities",
    placeholder: "English, Telugu, leda Tenglish lo question type cheyandi...",
    send: "Send",
    sending: "Sending...",
    thinking: "Verified college documents lo search chestondi...",
    footerNote: "Official FAQs & PDFs nundi matrame answers · Fake info ivvadu",
  },
};
