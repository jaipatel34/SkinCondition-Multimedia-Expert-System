"""ExplanationBuilder: turns an inference result into explanations, reference photos, and a report."""
import base64
import html
from datetime import datetime

DISCLAIMER = ("This is a student project for education only. It is not a medical diagnosis. "
              "Always see a doctor about a skin problem that worries you.")
INSUFFICIENT_MESSAGE = ("We could not match your answers to any rule. Try answering the follow-up questions, "
                        "change 'unsure' answers if you can, or ask a doctor to look at the area.")

# Most serious first. Used to pick one care message when several conditions are tied.
CARE_SEVERITY = ["urgent", "see_doctor_soon", "see_doctor", "home_care"]

# Styling for the downloadable HTML report.
REPORT_STYLE = """body{font-family:Arial,Helvetica,sans-serif;max-width:860px;margin:24px auto;color:#222;padding:0 16px}
h1{font-size:22px;margin-bottom:4px} h2{font-size:17px;margin-top:22px} .muted{color:#666;font-size:13px}
table{border-collapse:collapse;width:100%;font-size:14px} td,th{border-bottom:1px solid #ddd;padding:8px;text-align:left}
.bar{display:inline-block;width:120px;height:10px;background:#eee;margin-right:8px;border-radius:5px;overflow:hidden}
.bar span{display:block;height:10px;background:#2f6fde}
.care{padding:10px 12px;border-radius:6px} .green{color:#1d6b2f} .orange{color:#9a5400} .red{color:#b3261e}
p.care.green{background:#e7f4e9} p.care.orange{background:#fdf0e1} p.care.red{background:#fbe9e7}
.note{background:#f4f4f4;padding:8px 12px;border-radius:6px;font-size:13px}
.imgs{display:flex;flex-wrap:wrap;gap:12px} figure{margin:0;width:200px} figure img{width:200px;border-radius:6px}
figcaption{font-size:12px;color:#555;text-align:center} li{margin-bottom:6px;font-size:14px}
"""


class ExplanationBuilder:
    def __init__(self, kb):
        self.kb = kb

    def conditions_to_show(self, result, top_n):
        """The top N ranked conditions, but never fewer than all the conditions tied for first."""
        count = top_n
        if len(result.tied_top) > count:
            count = len(result.tied_top)
        return result.ranked[:count]

    def summarize_matches(self, result, top_n=3):
        """One row per ranked condition: name, description, certainty, care level, and rules that fired."""
        rows = []
        for condition_id, cf in self.conditions_to_show(result, top_n):
            info = self.kb.get_condition(condition_id)

            rules = []
            for rule in result.fired_rules:
                if rule.conclusion == condition_id:
                    rules.append(rule.id)

            rows.append({"id": condition_id, "name": info["name"], "description": info["description"],
                         "cf": cf, "percent": round(cf * 100),
                         "care": info["care"]["label"], "care_color": info["care"]["color"], "rules": rules})
        return rows

    def build_explanation(self, result):
        """Headline, reasons, care advice, and next steps for the results page."""
        if result.status == "insufficient_info":
            return {"headline": "Not enough information", "reasons": [], "next_steps": [INSUFFICIENT_MESSAGE],
                    "notes": self.make_notes(result)}

        # Details for every condition tied for first place (usually just one).
        tied = []
        for condition_id, cf in result.tied_top:
            tied.append(self.kb.get_condition(condition_id))

        names = []
        descriptions = []
        conditions = []
        for condition in tied:
            names.append(condition["name"])
            descriptions.append(condition["description"])
            conditions.append({"name": condition["name"], "description": condition["description"]})
        names_text = " and ".join(names)

        percent = round(result.top[1] * 100)
        if result.status == "urgent":
            headline = f"Urgent: {names_text}"
        elif result.is_tie:
            headline = f"Tied for most likely: {names_text} ({percent}% certainty each)"
        else:
            headline = f"Most likely: {names_text} ({percent}% certainty)"

        # Care advice: use the most serious care level among the tied conditions.
        most_serious = tied[0]
        for condition in tied:
            if CARE_SEVERITY.index(condition["care_level"]) < CARE_SEVERITY.index(most_serious["care_level"]):
                most_serious = condition
        care = most_serious["care"]

        # Next steps from every tied condition, without repeating any.
        next_steps = []
        for condition in tied:
            for step in condition["next_steps"]:
                if step not in next_steps:
                    next_steps.append(step)

        return {"headline": headline, "description": " ".join(descriptions), "conditions": conditions,
                "reasons": result.explanation_lines(), "care": care,
                "next_steps": next_steps, "notes": self.make_notes(result)}

    def make_notes(self, result):
        """Extra warnings: low certainty, and questions answered 'unsure'."""
        notes = []
        if result.low_confidence:
            notes.append("Certainty is below 50%, so treat this result as a weak guess and consider seeing a doctor.")
        if result.unsure:
            readable = []
            for name in result.unsure:
                readable.append(name.replace("_", " "))
            asked = ", ".join(readable)
            notes.append(f"You answered 'unsure' to: {asked}. Rules that need these answers could not be used.")
        return notes

    def select_media(self, result, top_n=3):
        """Reference photos for each ranked condition: condition id -> list of photo paths."""
        media = {}
        for condition_id, cf in self.conditions_to_show(result, top_n):
            media[condition_id] = self.kb.get_media(condition_id)
        return media

    def render_html(self, result, user_image_png=None):
        """A self-contained HTML report the user can download or print."""
        exp = self.build_explanation(result)
        esc = html.escape          # makes text safe to put inside HTML

        # Ranked conditions table
        rows = ""
        for r in self.summarize_matches(result):
            rows += (f"<tr><td><b>{esc(r['name'])}</b><br><span class='muted'>{esc(r['description'])}</span></td>"
                     f"<td><div class='bar'><span style='width:{r['percent']}%'></span></div>{r['percent']}%</td>"
                     f"<td class='{r['care_color']}'>{esc(r['care'])}</td><td>{', '.join(r['rules'])}</td></tr>")
        ranked_section = ""
        if rows:
            ranked_section = ("<h2>Ranked conditions</h2><table><tr><th>Condition</th><th>Certainty</th>"
                              "<th>Care level</th><th>Rules</th></tr>" + rows + "</table>")

        # Descriptions of the top (or tied) conditions
        descriptions = ""
        for condition in exp.get("conditions", []):
            descriptions += f"<p><b>{esc(condition['name'])}:</b> {esc(condition['description'])}</p>"

        # Care advice
        care_html = ""
        if exp.get("care"):
            care = exp["care"]
            care_html = f"<p class='care {care['color']}'><b>{esc(care['label'])}:</b> {esc(care['advice'])}</p>"

        # Notes
        notes = ""
        for note in exp["notes"]:
            notes += f"<p class='note'>{esc(note)}</p>"

        # Reasons
        reasons_section = ""
        if exp["reasons"]:
            reasons = ""
            for line in exp["reasons"]:
                reasons += f"<li>{esc(line)}</li>"
            reasons_section = "<h2>Why the system reached this result</h2><ul>" + reasons + "</ul>"

        # Next steps
        steps = ""
        for step in exp["next_steps"]:
            steps += f"<li>{esc(step)}</li>"

        # Photos: the user's photo first, then the reference photos
        images = ""
        if user_image_png:
            images += self.make_figure(user_image_png, "Your photo")
        media = self.select_media(result)
        for condition_id in media:
            for path in media[condition_id]:
                if path.suffix.lower() in (".jpg", ".jpeg"):
                    mime = "image/jpeg"
                else:
                    mime = "image/png"
                caption = "Reference: " + self.kb.get_condition(condition_id)["name"]
                images += self.make_figure(path.read_bytes(), caption, mime)
        images_section = ""
        if images:
            images_section = "<h2>Compare with reference images</h2><div class='imgs'>" + images + "</div>"

        date = datetime.now().strftime("%b %d, %Y %I:%M %p")

        page = "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Skin Condition Report</title><style>\n"
        page += REPORT_STYLE
        page += "</style></head><body>\n"
        page += f"<h1>{esc(exp['headline'])}</h1><p class='muted'>Skin Condition Multimedia Expert System · {date}</p>\n"
        page += descriptions + care_html + notes + "\n"
        page += ranked_section + "\n"
        page += reasons_section + "\n"
        page += f"<h2>Recommended next steps</h2><ul>{steps}</ul>\n"
        page += images_section + "\n"
        page += f"<p class='muted'>{esc(DISCLAIMER)}</p></body></html>"
        return page

    @staticmethod
    def make_figure(data_bytes, caption, mime="image/png"):
        """One photo with a caption, embedded directly in the HTML."""
        data = base64.b64encode(data_bytes).decode()
        return f"<figure><img src='data:{mime};base64,{data}'><figcaption>{html.escape(caption)}</figcaption></figure>"
