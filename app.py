"""User Interface module (Streamlit). Run with:  streamlit run app.py"""
import cv2
import pandas as pd
import streamlit as st

from core.case import Case
from core.explanation_builder import ExplanationBuilder
from core.image_processor import ImageProcessor
from core.inference_engine import InferenceEngine
from core.knowledge_base import KnowledgeBase
from core.questions import DEMOGRAPHICS, DURATION_OPTIONS, MULTI_QUESTIONS, YES_NO_QUESTIONS, follow_ups_for

st.set_page_config(page_title="Skin Condition Expert System", page_icon="🩺", layout="wide")

NO_PHOTOS_MESSAGE = "No reference photos installed yet. Run `python tools/fetch_scin.py` to download them from SCIN."


@st.cache_resource
def load_system():
    """Load the knowledge base once and reuse it every time the page reruns."""
    kb = KnowledgeBase().load()
    engine = InferenceEngine(kb)
    explainer = ExplanationBuilder(kb)
    processor = ImageProcessor()
    return kb, engine, explainer, processor


def show_sidebar():
    st.sidebar.title("Skin Condition Expert System")
    st.sidebar.caption("CIS 4930 Multimedia Expert Systems · Fall 2026")
    st.sidebar.write("This system is for education purposes and not for real medical diagnosis")
    if st.sidebar.button("Start over"):
        st.session_state.clear()
        st.rerun()


def color_swatches(colors):
    """Show the photo's main colors as small colored squares."""
    chips = ""
    for hex_color, share in colors:
        chips += (f"<span style='display:inline-block;width:28px;height:28px;border-radius:6px;background:{hex_color};"
                  f"margin-right:6px;border:1px solid #ccc' title='{hex_color} · {share:.0%}'></span>")
    st.markdown(f"<div>Main colors in this photo: {chips}</div>", unsafe_allow_html=True)


def step_upload(processor):
    """Step 1: upload up to 3 photos. Returns the photos that opened correctly."""
    st.header("1. Upload photos")
    st.write("Upload 1 to 3 clear photos: one close-up and one from farther away.")
    files = st.file_uploader("Photos (PNG or JPEG)", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
    if files is None:
        files = []
    if len(files) > 3:
        st.warning("Only the first 3 photos will be used.")
    files = files[:3]

    accepted = []
    columns = st.columns(3)
    for i in range(len(files)):
        file = files[i]
        with columns[i]:
            result = processor.process(file.name, file.getvalue())
            if "image" not in result:
                st.error(result["issues"][0])
                continue
            st.image(result["image"], channels="BGR", caption=file.name, use_container_width=True)
            st.caption(f"Sharpness {result['sharpness']} · Brightness {result['brightness']} · "
                       f"{result['width']}x{result['height']}")
            for issue in result["issues"]:
                st.warning(issue)
            if result["ok"]:
                st.success("Photo quality looks good.")
            color_swatches(result["colors"])
            accepted.append(result["image"])
    return accepted


def labeled_examples(kb):
    """Show one labeled reference photo per condition, so the user can compare while answering."""
    examples = []
    for condition_id in kb.conditions:
        photos = kb.get_media(condition_id)
        if photos:
            examples.append((kb.conditions[condition_id]["name"], photos[0]))

    with st.expander("Compare your photo with labeled examples", expanded=True):
        if not examples:
            st.caption(NO_PHOTOS_MESSAGE)
            return
        st.caption("Look for the same features in your photo (rings, scale, colors, bumps). "
                   "If you can't tell, answer 'unsure'.")
        per_row = 5
        for start in range(0, len(examples), per_row):
            row = examples[start:start + per_row]
            columns = st.columns(per_row)
            for i in range(len(row)):
                name, path = row[i]
                columns[i].image(str(path), caption=name, width=130)


def step_questions(case, kb):
    """Step 2: the questionnaire. Every answer is saved into the case."""
    st.header("2. Answer a few questions")
    st.caption("Look at your photo while you answer. Pick 'unsure' if you don't know.")
    labeled_examples(kb)

    # Multi-select questions, split across two columns.
    left, right = st.columns(2)
    position = 0
    for fact in MULTI_QUESTIONS:
        question, options = MULTI_QUESTIONS[fact]
        if position % 2 == 0:
            column = left
        else:
            column = right
        with column:
            # format_func turns each stored value (like "round_patch") into its label for display.
            picked = st.multiselect(question, list(options), format_func=options.get, key=fact)
            case.set_fact(fact, picked)
        position += 1

    duration = st.selectbox("How long have you had it?", DURATION_OPTIONS, key="duration")
    case.set_fact("duration", duration)

    for fact in YES_NO_QUESTIONS:
        answer = st.radio(YES_NO_QUESTIONS[fact], ["unsure", "yes", "no"], horizontal=True, key=fact)
        case.set_fact(fact, answer)

    # Follow-up questions only appear for some answers (for example a ring-shaped patch).
    follow_ups = follow_ups_for(case.get_fact("lesion_types"))
    if follow_ups:
        st.subheader("Follow-up questions")
        st.caption("These appear because of what you picked above. They help narrow down the result.")
        for fact in follow_ups:
            answer = st.radio(follow_ups[fact], ["unsure", "yes", "no"], horizontal=True, key=fact)
            case.set_fact(fact, answer, source="follow_up")

    with st.expander("Optional: about you (used only to check fairness, never to decide the result)"):
        for fact in DEMOGRAPHICS:
            label = fact.replace("_", " ").title()
            case.set_fact(fact, st.selectbox(label, DEMOGRAPHICS[fact], key=fact))


def show_care_box(care):
    """Show the care advice in green, orange, or red."""
    message = f"**{care['label']}:** {care['advice']}"
    if care["color"] == "green":
        st.success(message)
    elif care["color"] == "orange":
        st.warning(message)
    else:
        st.error(message)


def show_results(result, explainer, photos):
    """Step 3: the results page."""
    st.header("3. Results")
    exp = explainer.build_explanation(result)

    # Headline
    if result.status == "urgent":
        st.error(f"### {exp['headline']}\n{exp['care']['advice']}")
    elif result.status == "insufficient_info":
        st.warning(f"### {exp['headline']}\n{exp['next_steps'][0]}")
    else:
        st.subheader(exp["headline"])
        if result.is_tie:
            st.caption("These conditions are tied for the highest certainty, so all of them are shown.")
            for condition in exp["conditions"]:
                st.markdown(f"**{condition['name']}:** {condition['description']}")
        else:
            st.write(exp["description"])
        show_care_box(exp["care"])

    for note in exp["notes"]:
        st.info(note)
    if result.status == "insufficient_info":
        return

    # Ranked list: bar chart and table
    rows = explainer.summarize_matches(result)
    names = []
    percents = []
    table_rows = []
    for r in rows:
        names.append(r["name"])
        percents.append(r["percent"])
        table_rows.append({"Condition": r["name"], "Certainty": f"{r['percent']}%",
                           "Care level": r["care"], "Rules": ", ".join(r["rules"])})

    chart_column, table_column = st.columns([3, 2])
    with chart_column:
        chart_data = pd.DataFrame({"Condition": names, "Certainty (%)": percents})
        st.bar_chart(chart_data, x="Condition", y="Certainty (%)", horizontal=True)
    with table_column:
        st.dataframe(pd.DataFrame(table_rows), hide_index=True, use_container_width=True)

    st.subheader("About each condition in the list")
    for r in rows:
        st.markdown(f"- **{r['name']}** ({r['percent']}%): {r['description']}")

    st.subheader("Why the system reached this result")
    for line in exp["reasons"]:
        st.markdown(f"- {line}")

    st.subheader("Recommended next steps")
    for step in exp["next_steps"]:
        st.markdown(f"- {step}")

    # Photos: the user's first photo, then the reference photos
    st.subheader("Compare your photo with reference images")
    media = explainer.select_media(result)
    tiles = []                                # (image, color order, caption)
    if photos:
        tiles.append((photos[0], "BGR", "Your photo"))
    has_reference_photos = False
    for condition_id in media:
        name = explainer.kb.get_condition(condition_id)["name"]
        for path in media[condition_id]:
            tiles.append((str(path), "RGB", name))
            has_reference_photos = True

    columns = st.columns(max(len(tiles), 1))
    for i in range(len(tiles)):
        image, channels, caption = tiles[i]
        columns[i].image(image, channels=channels, caption=caption, use_container_width=True)
    if not has_reference_photos:
        st.caption(NO_PHOTOS_MESSAGE)

    # Download report
    user_png = None
    if photos:
        user_png = cv2.imencode(".png", photos[0])[1].tobytes()
    st.download_button("Download report (HTML)", explainer.render_html(result, user_png),
                       file_name="skin_report.html", mime="text/html")
    st.caption(f"Inference time: {result.seconds * 1000:.2f} ms · {len(result.fired_rules)} rule(s) fired")


def main():
    kb, engine, explainer, processor = load_system()
    show_sidebar()
    st.title("Skin Condition Multimedia Expert System")
    st.write("Upload a photo, answer a few questions, and get a ranked list of possible conditions "
             "with an explanation and next steps.")

    photos = step_upload(processor)
    case = Case(images=photos)
    step_questions(case, kb)

    if st.button("Check my skin", type="primary"):
        problems = case.validate_answers()
        if not photos:
            problems.insert(0, "Please upload at least one photo.")
        if problems:
            for problem in problems:
                st.error(problem)
        else:
            st.session_state["result"] = engine.evaluate(case)

    if "result" in st.session_state:
        show_results(st.session_state["result"], explainer, photos)


if __name__ == "__main__":
    main()
