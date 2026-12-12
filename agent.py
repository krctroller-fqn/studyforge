# ---------- 1. TOOLS WE NEED ----------
import re                      # finds the video ID inside the link
import html                    # keeps flashcard text safe on the page
import streamlit as st         # makes the website
from youtube_transcript_api import YouTubeTranscriptApi   # gets the video's words
from google import genai       # talks to Gemini
from google.genai import types # lets Gemini read a video link directly

# ---------- 2. YOUR SETTINGS ----------
API_KEY = st.secrets["GEMINI_API_KEY"]   # your Gemini key
MODEL = "gemini-3.8-flash"        # the Gemini model

# ---------- 3. PAGE SETUP ----------
st.set_page_config(page_title="StudyForge AI", page_icon="📚", layout="centered")

# ---------- 4. DESIGN (CSS) ----------
# This block only controls how the page looks: one font, one blue, big clear text.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, .stApp, button, input, textarea, p, li, span, div, label { font-family:'Inter',sans-serif; }
#MainMenu, footer, [data-testid="stHeader"] { display:none; }
.block-container { max-width:900px; padding-top:2rem; padding-bottom:4rem; }

.hero { text-align:center; padding:1.5rem 0 1rem; }
.hero h1 { font-size:2.8rem; font-weight:800; color:#111827; margin:0; }
.hero h1 span { color:#1D4ED8; }
.hero p { color:#374151; font-size:1.1rem; margin-top:.5rem; }

.stButton > button, .stDownloadButton > button {
    width:100%; background:#1D4ED8; color:#FFFFFF; border:none; border-radius:10px;
    padding:.8rem 1rem; font-size:1.05rem; font-weight:600; }
.stButton > button:hover, .stDownloadButton > button:hover { background:#1E40AF; color:#FFFFFF; }

.card { background:#FFFFFF; border:2px solid #D1D5DB; border-left:6px solid #1D4ED8;
        border-radius:12px; padding:1rem 1.2rem; margin-bottom:12px; }
.card .n { color:#1D4ED8; font-size:.8rem; font-weight:700; letter-spacing:.08em; }
.card .q { color:#111827; font-weight:600; font-size:1.05rem; margin:.3rem 0 .6rem; }
.card .a { color:#111827; background:#EFF6FF; border-radius:8px; padding:.6rem .8rem; }

@media (max-width:768px) { .hero h1 { font-size:2rem; } }   /* makes it fit phones */
</style>
""", unsafe_allow_html=True)

# ---------- 5. TITLE AT THE TOP ----------
st.markdown("""
<div class="hero">
  <h1>Study<span>Forge</span></h1>
  <p>Paste a YouTube lecture. Get notes, MCQs and flashcards.</p>
</div>
""", unsafe_allow_html=True)


# ---------- 6. HELPER FUNCTIONS ----------
def get_video_id(url):
    # Takes the 11-letter video ID out of any YouTube link
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def split_sections(text):
    # Gemini's answer has marker lines (===NOTES=== etc.).
    # This cuts the answer into parts so each part goes in its own tab.
    out = {}
    for key in ["NOTES", "MCQS", "ANSWERS", "FLASHCARDS"]:
        m = re.search(rf"={{3}}{key}={{3}}(.*?)(?=={{3}}[A-Z]+={{3}}|\Z)", text, re.S)
        out[key] = m.group(1).strip() if m else ""
    return out


# ---------- 7. INPUT BOX AND OPTIONS ----------
with st.container(border=True):
    link = st.text_input("YouTube link", placeholder="https://www.youtube.com/watch?v=...")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**Create**")                       # what to make
        want_notes = st.checkbox("One-page notes", True)
        want_mcq = st.checkbox("MCQs", True)
        want_cards = st.checkbox("Flashcards", True)
    with c2:
        st.markdown("**Style**")                        # how to make it
        language = st.selectbox("Output language", ["English", "Urdu", "Hindi"])
        level = st.selectbox("Difficulty", ["Easy", "Medium", "Hard"], index=1)
    with c3:
        st.markdown("**Amount**")                       # how many
        n_mcq = st.slider("Number of MCQs", 5, 20, 10)
        n_cards = st.slider("Number of flashcards", 5, 20, 10)

go = st.button("Generate")

# ---------- 8. THE AGENT (runs when you click Generate) ----------
if go:
    video_id = get_video_id(link.strip())
    if not video_id:
        st.error("Link is not correct. Paste a full YouTube link.")
        st.stop()
    if not (want_notes or want_mcq or want_cards):
        st.error("Select at least one thing to create.")
        st.stop()

    # 8a. Try to get the video's words from YouTube
    transcript_text = None
    try:
        with st.spinner("Reading the video's words..."):
            tr = YouTubeTranscriptApi().fetch(video_id, languages=["en", "hi", "ur"])
            transcript_text = " ".join(p.text for p in tr)
    except Exception as e:
        # 8b. If it fails, tell you the real reason. Backup method starts below.
        msg = str(e).lower()
        if "block" in msg:
            st.info("YouTube blocked the transcript request. Gemini will read the video directly.")
        elif "disabled" in msg or "no transcript" in msg:
            st.info("No usable subtitles. Gemini will try to read the video directly.")
        else:
            st.info("Transcript error. Gemini will try to read the video directly.")

    # 8c. Build the instructions for Gemini from your options
    parts = []
    if want_notes:
        parts.append("===NOTES===\nOne-page notes with headings and bullet points.")
    if want_mcq:
        parts.append(f"===MCQS===\n{n_mcq} MCQs, {level} level. Each has options A, B, C, D. "
                     "Do NOT show answers here.\n===ANSWERS===\nA numbered list of correct answers.")
    if want_cards:
        parts.append(f"===FLASHCARDS===\n{n_cards} flashcards. Use exactly this plain format, "
                     "no bold, no numbering:\nQ: question\nA: answer")

    base_prompt = (f"Write in {language}. Make only these sections. "
                   "Start each section with its marker line exactly as written.\n\n"
                   + "\n\n".join(parts))

    # 8d. Send to Gemini: transcript if we have it, otherwise the video link
    if transcript_text:
        contents = f"Read this video transcript.\n\n{base_prompt}\n\nTranscript:\n{transcript_text}"
    else:
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        contents = types.Content(parts=[
            types.Part(file_data=types.FileData(file_uri=video_url)),
            types.Part(text="Watch and listen to this video.\n\n" + base_prompt),
        ])

    try:
        with st.spinner("AI is writing your study pack..."):
            client = genai.Client(api_key=API_KEY)
            resp = client.models.generate_content(model=MODEL, contents=contents)
        st.session_state["result"] = resp.text    # keeps the answer on the page
    except Exception as e:
        st.error("Gemini error. The video may be private or too long, or the free limit is reached. Wait a minute and try again.")
        st.caption(str(e)[:300])
        st.stop()

# ---------- 9. SHOW THE RESULT ----------
if "result" in st.session_state:
    raw = st.session_state["result"]
    sec = split_sections(raw)
    labels, keys = [], []
    if sec["NOTES"]:
        labels.append("Notes"); keys.append("NOTES")
    if sec["MCQS"]:
        labels.append("MCQs"); keys.append("MCQS")
    if sec["FLASHCARDS"]:
        labels.append("Flashcards"); keys.append("FLASHCARDS")

    if not labels:
        st.markdown(raw)          # if Gemini ignored the format, just show the text
    else:
        tabs = st.tabs(labels)    # one tab for each part
        for tab, key in zip(tabs, keys):
            with tab:
                if key == "NOTES":
                    st.markdown(sec["NOTES"])
                elif key == "MCQS":
                    st.markdown(sec["MCQS"])
                    if sec["ANSWERS"]:
                        with st.expander("Show answers"):   # answers hidden until clicked
                            st.markdown(sec["ANSWERS"])
                else:
                    clean = sec["FLASHCARDS"].replace("**", "")
                    cards = re.findall(r"Q:\s*(.*?)\s*A:\s*(.*?)(?=\n\s*Q:|\Z)", clean, re.S)
                    if not cards:
                        st.markdown(sec["FLASHCARDS"])
                    for i, (q, a) in enumerate(cards, 1):
                        st.markdown(
                            f'<div class="card"><div class="n">CARD {i}</div>'
                            f'<div class="q">{html.escape(q.strip())}</div>'
                            f'<div class="a">{html.escape(a.strip())}</div></div>',
                            unsafe_allow_html=True)

    # 10. Download button: saves everything as a text file
    st.download_button("Download everything", raw, file_name="study_pack.txt")