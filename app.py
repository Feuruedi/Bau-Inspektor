import streamlit as st
import pdfplumber
import pandas as pd
import re

st.set_page_config(page_title="Bau-Prüf-Zentrale PRO", layout="wide")

# --- HILFSFUNKTIONEN ---
def normalize_oz_key(text):
    if not text: return ""
    return re.sub(r'\D', '', str(text)).lstrip('0')

def clean_val(text):
    if text is None: return 0.0
    s = str(text).strip().replace('%', '')
    if ',' in s and '.' in s: s = s.replace('.', '').replace(',', '.')
    elif ',' in s: s = s.replace(',', '.')
    s = re.sub(r'[^\d\.-]', '', s)
    try: return float(s)
    except: return 0.0

# --- PARSER ---
def parse_mpel_final(file):
    data = []
    with pdfplumber.open(file) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if not text: continue
            for line in text.split('\n'):
                if re.match(r'^\s*90', line.strip()):
                    pct_matches = list(re.finditer(r'([\d\.,]+)\s*%', line))
                    if pct_matches:
                        last_pct = pct_matches[-1]
                        prozent = clean_val(last_pct.group(1))
                        parts = line[:last_pct.start()].strip().split()
                        zuwachs = clean_val(parts[-1]) if parts else 0.0
                        oz_raw = " ".join(line.split()[:3])
                        data.append({"Key": normalize_oz_key(oz_raw), "Display": oz_raw, "MPEL_Zuwachs": zuwachs, "Prozent": prozent})
    return pd.DataFrame(data).drop_duplicates("Key") if data else pd.DataFrame()

def parse_aufmass_data_with_pages(file):
    oz_sums = {}
    oz_pages = {} # Speichert die Seiten für jede OZ
    with pdfplumber.open(file) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            p_num = i + 1
            oz_match = re.search(r"OZ\s*[:\s]*([\d\.\s]+)", text, re.I)
            if oz_match:
                curr_oz = normalize_oz_key(oz_match.group(1))
                if curr_oz not in oz_pages: oz_pages[curr_oz] = []
                oz_pages[curr_oz].append(str(p_num))
                for line in text.split('\n'):
                    if "summe" in line.lower():
                        val = clean_val(line.split()[-1])
                        if val > 0:
                            oz_sums[curr_oz] = oz_sums.get(curr_oz, 0) + val
    return oz_sums, oz_pages

def parse_formal_check(file):
    sheets, annexes = [], []
    with pdfplumber.open(file) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            p_num = i + 1
            norm = re.sub(r'\s+', '', text).lower()
            if "lfdnr" in norm or "aufmaßderbaustelle" in norm:
                annexes.append({"Seite": p_num, "Typ": "Anlage/Skizze"})
            sh_match = re.search(r"B\s*l\s*a\s*t\s*t\s*N\s*r\s*[\.:\s]*(\d+)", text, re.I)
            if sh_match:
                an_sig = "Mirko Veth" in text or "i.A." in text
                ag_field = "Für den Auftraggeber" in text
                sheets.append({"Blatt": sh_match.group(1), "Seite": p_num, "Unterschrift AN": "✅" if an_sig else "❌", "Feld AG": "✅" if ag_field else "❌"})
    return sheets, annexes

# --- UI ---
st.title("🏗️ Bau-Prüf-Zentrale PRO")

c1, c2, c3 = st.columns(3)
with c1: f_d11 = st.file_uploader("1. D.11 Datei (Optional)", type=["d11", "da11", "txt"])
with c2: f_mpel = st.file_uploader("2. MPEL PDF (Soll)", type="pdf")
with c3: f_auf = st.file_uploader("3. Aufmaß PDF (Belege/Ist)", type="pdf")

if f_auf and f_mpel:
    mpel_df = parse_mpel_final(f_mpel)
    auf_sums, auf_pages = parse_aufmass_data_with_pages(f_auf)
    sheets, annexes = parse_formal_check(f_auf)

    t1, t2, t3, t4 = st.tabs(["📊 Mengen-Abgleich", "⚠️ Überschreitungen", "📑 Signaturcheck", "📎 Anlagen"])

    with t1:
        if not mpel_df.empty:
            res_list = []
            for _, row in mpel_df.iterrows():
                key = row['Key']
                soll, ist = row['MPEL_Zuwachs'], auf_sums.get(key, 0.0)
                diff = round(ist - soll, 3)
                pages = ", ".join(list(set(auf_pages.get(key, []))))
                res_list.append({"Position": row['Display'], "MPEL (Soll)": soll, "Aufmaß (Ist)": ist, "Diff": diff, "Status": "✅" if abs(diff) < 0.01 else "❌", "Fundstellen (Seite)": pages})
            st.dataframe(pd.DataFrame(res_list), use_container_width=True)

    with t2:
        over = mpel_df[mpel_df['Prozent'] > 110.0]
        st.table(over[["Display", "MPEL_Zuwachs", "Prozent"]])
    with t3: st.dataframe(pd.DataFrame(sheets))
    with t4: st.table(pd.DataFrame(annexes))