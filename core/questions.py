"""Questionnaire definitions: fact names, friendly labels, and when follow-ups are shown.

MULTI_QUESTIONS maps each fact name to (question text, {answer value: label shown to the user}).
"""

MULTI_QUESTIONS = {
    "lesion_types": ("What do you see? (pick all that apply)", {
        "pimples": "Pimples", "blackheads": "Blackheads", "whiteheads": "Whiteheads",
        "rash": "Rash", "round_patch": "Round or ring-shaped patch", "mole": "Mole or dark spot",
        "flat_spot": "Flat spot", "solid_nodule": "Firm, solid bump"}),
    "texture": ("How does it look and feel?", {
        "raised": "Raised", "bumpy": "Bumpy", "flat": "Flat", "smooth": "Smooth",
        "scaly": "Scaly", "crusty": "Crusty", "rough": "Rough like sandpaper", "flaky": "Flaky"}),
    "colors": ("Which colors does the spot have?", {
        "brown": "Brown", "black": "Black", "tan": "Tan", "red": "Red",
        "pink": "Pink", "white": "White", "blue": "Blue or gray"}),
    "surface": ("Do you see any of these on the surface?", {
        "bleeding": "Bleeding", "oozing": "Oozing", "open_sore": "Open sore",
        "blistering": "Blisters", "redness": "Ongoing redness",
        "visible_blood_vessels": "Small visible blood vessels", "central_scale": "Scale in the middle"}),
    "symptoms": ("How does it feel?", {
        "itching": "Itching", "burning": "Burning", "pain": "Pain", "tenderness": "Tender to touch",
        "growth": "Growing or getting bigger", "darkening": "Getting darker"}),
    "locations": ("Where on the body is it?", {
        "face": "Face", "scalp": "Scalp", "ears": "Ears", "neck": "Neck", "chest": "Chest",
        "back": "Back", "arms": "Arms", "hands": "Hands", "wrist": "Wrist", "legs": "Legs", "feet": "Feet"}),
    "other_symptoms": ("Any other symptoms?", {
        "fever": "Fever", "chills": "Chills", "fatigue": "Tiredness",
        "joint_pain": "Joint pain", "mouth_sores": "Mouth sores"}),
}

DURATION_OPTIONS = ["", "Less than 1 week", "1 to 4 weeks", "1 to 6 months", "More than 6 months"]

YES_NO_QUESTIONS = {
    "changed_recently": "Has the spot changed in size, shape, or color recently?",
    "stands_out": "Does it look different from your other spots or moles?",
    "irregular_pattern": "Is the shape or border uneven or irregular?",
}

FOLLOW_UPS = {
    # shown when the user picks a round or ring-shaped patch
    "round_patch": {
        "ring_raised_scaly_edge": "Is the edge of the patch raised and scaly?",
        "ring_clearer_center": "Is the center clearer or lighter than the edge?",
    },
    # shown when the user picks a rash
    "rash": {
        "new_contact_item": "Did it start after you used or touched something new (watchband, jewelry, soap, lotion, plant)?",
        "rash_follows_contact_area": "Does the rash stay only where that item touched your skin?",
    },
}

DEMOGRAPHICS = {
    "age_group": ["Prefer not to say", "Under 18", "18-39", "40-64", "65+"],
    # Fitzpatrick skin types I to VI, shown by their typical skin description.
    "skin_type": ["Prefer not to say",
                  "Very fair, often red hair or freckles",
                  "Fair",
                  "Medium",
                  "Olive or light brown",
                  "Brown",
                  "Dark brown to black"],
}


def follow_ups_for(lesion_types):
    """Return the follow-up questions triggered by what the user picked in 'What do you see?'."""
    if lesion_types is None:
        lesion_types = []
    questions = {}
    for trigger in FOLLOW_UPS:
        if trigger in lesion_types:
            for fact in FOLLOW_UPS[trigger]:
                questions[fact] = FOLLOW_UPS[trigger][fact]
    return questions
