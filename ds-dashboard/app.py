import json
import os
import anthropic
import streamlit as st
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data.json"

STATUS_COLORS = {
    "kritiek": "#ef4444",
    "aandacht": "#f97316",
    "in-uitvoering": "#3b82f6",
    "afgerond": "#22c55e",
    "on-hold": "#6b7280",
    "terugkerend": "#eab308",
    "open": "#8b5cf6",
}

STATUS_EMOJI = {
    "kritiek": "🔴",
    "aandacht": "🟠",
    "in-uitvoering": "🔵",
    "afgerond": "🟢",
    "on-hold": "⚫",
    "terugkerend": "🟡",
    "open": "🟣",
}

STATUS_ORDER = ["kritiek", "aandacht", "in-uitvoering", "terugkerend", "on-hold", "afgerond"]


def load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def status_badge(status: str) -> str:
    color = STATUS_COLORS.get(status, "#6b7280")
    emoji = STATUS_EMOJI.get(status, "⚪")
    return f'<span style="background:{color};color:white;padding:2px 10px;border-radius:12px;font-size:0.75rem;font-weight:600;">{emoji} {status}</span>'


def render_dashboard(data):
    st.title("📊 DS-team Voortgangsdashboard")
    st.caption(f"Team: {data['meta']['team']} · Periode: {data['meta']['periode']} · Bijgewerkt: {data['meta']['last_updated']}")

    # ── Filters ──────────────────────────────────────────────────────────────
    col1, col2 = st.columns(2)
    with col1:
        alle_statussen = ["Alle"] + STATUS_ORDER
        status_filter = st.selectbox("Filter op status", alle_statussen)
    with col2:
        alle_eigenaren = sorted({e for t in data["trajecten"] for e in t["eigenaren"]})
        eigenaar_filter = st.selectbox("Filter op eigenaar", ["Alle"] + alle_eigenaren)

    # ── Summary metrics ───────────────────────────────────────────────────────
    trajecten = data["trajecten"]
    kritiek = sum(1 for t in trajecten if t["status"] == "kritiek")
    aandacht = sum(1 for t in trajecten if t["status"] == "aandacht")
    bezig = sum(1 for t in trajecten if t["status"] == "in-uitvoering")
    afgerond = sum(1 for t in trajecten if t["status"] == "afgerond")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🔴 Kritiek", kritiek)
    m2.metric("🟠 Aandacht", aandacht)
    m3.metric("🔵 In uitvoering", bezig)
    m4.metric("🟢 Afgerond", afgerond)

    st.divider()

    # ── Filter trajecten ──────────────────────────────────────────────────────
    gefilterd = trajecten
    if status_filter != "Alle":
        gefilterd = [t for t in gefilterd if t["status"] == status_filter]
    if eigenaar_filter != "Alle":
        gefilterd = [t for t in gefilterd if eigenaar_filter in t["eigenaren"]]

    # Sorteer op prioriteit
    gefilterd = sorted(gefilterd, key=lambda t: STATUS_ORDER.index(t["status"]) if t["status"] in STATUS_ORDER else 99)

    if not gefilterd:
        st.info("Geen trajecten gevonden voor deze filters.")
        return

    # ── Traject kaarten ───────────────────────────────────────────────────────
    for traject in gefilterd:
        with st.expander(f"{STATUS_EMOJI.get(traject['status'], '⚪')} **{traject['titel']}** · {', '.join(traject['eigenaren'])} · _{traject['laatste_update']}_", expanded=(traject["status"] == "kritiek")):
            st.markdown(status_badge(traject["status"]), unsafe_allow_html=True)
            st.markdown("")

            for item in traject["items"]:
                kleur = STATUS_COLORS.get(item["status"], "#6b7280")
                st.markdown(
                    f'<div style="border-left:3px solid {kleur};padding-left:10px;margin:4px 0;font-size:0.9rem;">'
                    f'{STATUS_EMOJI.get(item["status"], "⚪")} {item["tekst"]}</div>',
                    unsafe_allow_html=True,
                )

            if traject["acties"]:
                st.markdown("**📌 Openstaande acties:**")
                for actie in traject["acties"]:
                    deadline = actie["deadline"] or "geen deadline"
                    st.markdown(f"- {actie['tekst']} — *{actie['eigenaar']}* · `{deadline}`")


def render_acties(data):
    st.title("📌 Openstaande acties")

    alle_acties = []
    for traject in data["trajecten"]:
        for actie in traject["acties"]:
            alle_acties.append({
                "traject": traject["titel"],
                "traject_status": traject["status"],
                "actie": actie["tekst"],
                "eigenaar": actie["eigenaar"],
                "deadline": actie["deadline"] or "n.b.",
            })

    if not alle_acties:
        st.success("Geen openstaande acties!")
        return

    # Groepeer op eigenaar
    eigenaren = sorted({a["eigenaar"] for a in alle_acties})
    eigenaar_filter = st.selectbox("Filter op eigenaar", ["Alle"] + eigenaren)

    gefilterd = alle_acties if eigenaar_filter == "Alle" else [a for a in alle_acties if a["eigenaar"] == eigenaar_filter]

    for actie in gefilterd:
        kleur = STATUS_COLORS.get(actie["traject_status"], "#6b7280")
        st.markdown(
            f'<div style="border:1px solid {kleur};border-left:4px solid {kleur};border-radius:6px;padding:10px 14px;margin:6px 0;">'
            f'<strong>{actie["actie"]}</strong><br>'
            f'<small>📁 {actie["traject"]} · 👤 {actie["eigenaar"]} · 📅 {actie["deadline"]}</small>'
            f'</div>',
            unsafe_allow_html=True,
        )


def render_transcript(data):
    st.title("📝 Transcript verwerken")
    st.markdown(
        "Plak hieronder de ruwe tekst van een vergadering of notulen. "
        "Claude analyseert het en werkt de trajecten en acties bij in `data.json`."
    )

    api_key = os.environ.get("ANTHROPIC_API_KEY") or st.text_input(
        "Anthropic API key", type="password", help="Sla op als env var ANTHROPIC_API_KEY om dit te vermijden."
    )

    transcript = st.text_area("Plak transcript hier", height=300, placeholder="Meeting notulen, Teams-transcript, …")

    if st.button("🤖 Verwerk transcript", disabled=not (api_key and transcript)):
        with st.spinner("Claude analyseert het transcript…"):
            try:
                client = anthropic.Anthropic(api_key=api_key)

                system_prompt = """Je bent een assistent die vergadernotulen van een data science team verwerkt naar gestructureerde JSON.

De bestaande data heeft deze structuur per traject:
{
  "id": <int>,
  "titel": "<string>",
  "status": "<kritiek|aandacht|in-uitvoering|afgerond|on-hold|terugkerend>",
  "eigenaren": ["<naam>"],
  "laatste_update": "<maand jaar>",
  "items": [{"status": "<zelfde opties + open>", "tekst": "<string>"}],
  "acties": [{"tekst": "<string>", "eigenaar": "<naam>", "deadline": "<string of null>"}]
}

Geef een JSON object terug met:
{
  "updates": [
    {
      "traject_id": <int of null als nieuw>,
      "titel": "<string>",
      "status": "<status>",
      "eigenaren": [...],
      "laatste_update": "<maand jaar>",
      "nieuwe_items": [...],
      "nieuwe_acties": [...],
      "afgeronde_acties": ["<tekst van afgeronde acties>"]
    }
  ],
  "samenvatting": "<korte samenvatting van wijzigingen>"
}

Wees conservatief: voeg alleen toe wat echt in het transcript staat. Maak geen aannames."""

                bestaande_trajecten = json.dumps(
                    [{"id": t["id"], "titel": t["titel"], "status": t["status"]} for t in data["trajecten"]],
                    ensure_ascii=False
                )

                message = client.messages.create(
                    model="claude-opus-4-8",
                    max_tokens=4096,
                    system=system_prompt,
                    messages=[{
                        "role": "user",
                        "content": f"Bestaande trajecten:\n{bestaande_trajecten}\n\nTranscript:\n{transcript}"
                    }]
                )

                response_text = message.content[0].text

                # Extraheer JSON uit response
                start = response_text.find("{")
                end = response_text.rfind("}") + 1
                if start == -1:
                    st.error("Geen geldige JSON gevonden in de response.")
                    st.text(response_text)
                    return

                updates_json = json.loads(response_text[start:end])

                st.success(f"✅ {updates_json.get('samenvatting', 'Verwerkt.')}")

                with st.expander("Bekijk voorgestelde wijzigingen"):
                    st.json(updates_json)

                if st.button("💾 Wijzigingen opslaan in data.json"):
                    _apply_updates(data, updates_json)
                    save_data(data)
                    st.success("Opgeslagen! Herlaad de pagina om wijzigingen te zien.")
                    st.rerun()

            except json.JSONDecodeError as e:
                st.error(f"JSON parse fout: {e}")
                st.text(response_text)
            except Exception as e:
                st.error(f"Fout: {e}")


def _apply_updates(data, updates_json):
    import datetime
    now = datetime.datetime.now().strftime("%B %Y")
    id_map = {t["id"]: t for t in data["trajecten"]}

    for update in updates_json.get("updates", []):
        tid = update.get("traject_id")
        if tid and tid in id_map:
            traject = id_map[tid]
            traject["status"] = update.get("status", traject["status"])
            traject["eigenaren"] = update.get("eigenaren", traject["eigenaren"])
            traject["laatste_update"] = update.get("laatste_update", now)
            traject["items"].extend(update.get("nieuwe_items", []))

            # Verwijder afgeronde acties
            afgerond = update.get("afgeronde_acties", [])
            traject["acties"] = [a for a in traject["acties"] if a["tekst"] not in afgerond]
            traject["acties"].extend(update.get("nieuwe_acties", []))
        elif not tid:
            # Nieuw traject
            new_id = max((t["id"] for t in data["trajecten"]), default=0) + 1
            data["trajecten"].append({
                "id": new_id,
                "titel": update["titel"],
                "status": update.get("status", "in-uitvoering"),
                "eigenaren": update.get("eigenaren", []),
                "laatste_update": update.get("laatste_update", now),
                "items": update.get("nieuwe_items", []),
                "acties": update.get("nieuwe_acties", []),
            })

    data["meta"]["last_updated"] = now


def main():
    st.set_page_config(
        page_title="DS Dashboard",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    data = load_data()

    tab1, tab2, tab3 = st.tabs(["📊 Dashboard", "📌 Acties", "📝 Transcript"])

    with tab1:
        render_dashboard(data)
    with tab2:
        render_acties(data)
    with tab3:
        render_transcript(data)


if __name__ == "__main__":
    main()
