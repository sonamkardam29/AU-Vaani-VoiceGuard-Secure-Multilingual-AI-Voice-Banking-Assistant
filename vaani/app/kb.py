"""RAG over the approved KB. TF-IDF char n-grams (handles Hinglish spellings); swap for FAISS + multilingual embeddings in the full build."""
import glob, os, re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Lightweight Hindi/Hinglish -> English concept expansion (stand-in for multilingual embeddings)
EXPAND = [
 (r"\bfd\b|fixed deposit|एफडी|सावधि", "fixed deposit FD interest tenure"),
 (r"\brd\b|recurring|आवर्ती", "recurring deposit RD"),
 (r"bachat|बचत|saving", "savings account"),
 (r"khata|खाता|account", "account"),
 (r"loan|karz|कर्ज|ऋण|लोन", "loan eligibility"),
 (r"\bemi\b|kist|किस्त|ईएमआई", "EMI instalment loan"),
 (r"byaj|ब्याज|interest|rate|dar\b|दर", "interest rate"),
 (r"card|कार्ड", "debit card"),
 (r"kho gaya|chori|lost|stolen|खो|चोरी", "card lost stolen block"),
 (r"otp|pin|cvv|password", "never share OTP PIN CVV"),
 (r"insurance|bima|बीमा", "insurance policy coverage"),
 (r"mutual|म्यूचुअल", "mutual fund investment"),
 (r"kyc|document|dastavez|दस्तावेज", "KYC identity proof address proof open account"),
 (r"kholna|kaise khol|खोल", "open account"),
]

def expand(q):
    ql = q.lower()
    return q + " " + " ".join(e for pat, e in EXPAND if re.search(pat, ql))

class KB:
    def __init__(self, folder, threshold=0.25):
        self.chunks = []; self.threshold = threshold
        for f in sorted(glob.glob(os.path.join(folder, "*.md"))):
            src = os.path.basename(f)
            for block in re.split(r"\n\s*\n", open(f, encoding="utf-8").read()):
                block = block.strip()
                if len(block) > 30 and not block.startswith("#"): self.chunks.append((src, block))
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
        self.m = self.vec.fit_transform([c[1] for c in self.chunks]) if self.chunks else None

    def search(self, q):
        if self.m is None: return None
        sims = cosine_similarity(self.vec.transform([expand(q)]), self.m)[0]
        i = int(sims.argmax())
        if sims[i] < self.threshold: return None   # abstain: no reliable answer
        return {"source": self.chunks[i][0], "text": self.chunks[i][1], "score": round(float(sims[i]), 2)}
