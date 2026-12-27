"""English and Telugu text for the public pages.

Templates call _("English text"). Text without a Telugu entry is shown in English.
"""
from flask import has_request_context, session

LANGUAGES = {"en": "English", "te": "తెలుగు"}

TELUGU = {
    # Names of places and positions
    "Praja Prathinidhi": "ప్రజా ప్రతినిధి",
    "District": "జిల్లా", "Mandal": "మండలం", "Village": "గ్రామం", "Ward": "వార్డు",
    "Districts": "జిల్లాలు", "Mandals": "మండలాలు", "Villages": "గ్రామాలు",
    "Sarpanch": "సర్పంచ్", "Deputy Sarpanch": "ఉప సర్పంచ్", "Ward Member": "వార్డు సభ్యులు",
    "MPTC": "ఎంపీటీసీ", "MPP": "ఎంపీపీ", "ZPTC": "జడ్పీటీసీ",
    "MPTC segment": "ఎంపీటీసీ స్థానం", "MPTC segments": "ఎంపీటీసీ స్థానాలు",
    "Gram panchayat": "గ్రామ పంచాయతీ", "Mandal and district level": "మండల, జిల్లా స్థాయి",
    "Mandal leaders": "మండల నాయకులు", "Ward members": "వార్డు సభ్యులు",
    # Navigation and buttons
    "Home": "హోమ్", "Search": "వెతకండి", "Report a problem": "సమస్యను తెలపండి",
    "Check a grievance": "ఫిర్యాదు స్థితి", "Skip to content": "విషయానికి వెళ్ళండి",
    "Show representatives": "ప్రతినిధులను చూపించు", "Call": "కాల్ చేయండి", "Email": "ఇమెయిల్",
    "Previous": "మునుపటి", "Next": "తదుపరి",
    "Share": "షేర్ చేయండి", "Copy link": "లింక్ కాపీ చేయండి", "Link copied": "లింక్ కాపీ అయింది",
    # Home
    "Who represents your village?": "మీ గ్రామ ప్రతినిధులు ఎవరు?",
    "Pick your village to see its sarpanch, ward members, MPTC, MPP and ZPTC, and how to reach them.":
        "మీ గ్రామాన్ని ఎంచుకోండి. సర్పంచ్, వార్డు సభ్యులు, ఎంపీటీసీ, ఎంపీపీ, జడ్పీటీసీ వివరాలు, సంప్రదించే మార్గం చూడండి.",
    "Choose a district": "జిల్లాను ఎంచుకోండి", "Choose a mandal": "మండలాన్ని ఎంచుకోండి",
    "Choose a village": "గ్రామాన్ని ఎంచుకోండి",
    "Or search by name": "లేదా పేరుతో వెతకండి",
    "Person, village or mandal": "వ్యక్తి, గ్రామం లేదా మండలం",
    "Who does what": "ఎవరి బాధ్యత ఏమిటి", "Browse by district": "జిల్లాల వారీగా చూడండి",
    "Heads the gram panchayat, chairs its meetings and the gram sabha, and sees that village works are carried out.":
        "గ్రామ పంచాయతీకి అధిపతి. పంచాయతీ సమావేశాలకు, గ్రామసభకు అధ్యక్షత వహిస్తారు. గ్రామ పనులు జరిగేలా చూస్తారు.",
    "Chosen by the ward members from among themselves. Acts for the sarpanch when the sarpanch is away.":
        "వార్డు సభ్యులు తమలో నుంచి ఎన్నుకుంటారు. సర్పంచ్ లేనప్పుడు బాధ్యతలు నిర్వహిస్తారు.",
    "Represents one ward in the gram panchayat. The first person to ask about drains, street lights and water in your lane.":
        "పంచాయతీలో ఒక వార్డుకు ప్రతినిధి. మీ వీధిలో కాలువలు, వీధి దీపాలు, నీటి గురించి ముందుగా అడగాల్సిన వ్యక్తి.",
    "Represents a group of one or more villages in the Mandal Parishad.":
        "మండల పరిషత్‌లో ఒకటి లేదా కొన్ని గ్రామాలకు ప్రతినిధి.",
    "President of the Mandal Parishad, chosen by the MPTC members from among themselves.":
        "మండల పరిషత్ అధ్యక్షులు. ఎంపీటీసీ సభ్యులు తమలో నుంచి ఎన్నుకుంటారు.",
    "Represents the whole mandal in the Zilla Parishad at district level.":
        "జిల్లా పరిషత్‌లో మొత్తం మండలానికి ప్రతినిధి.",
    # Profiles and lists
    "Vacant": "ఖాళీ", "Not recorded": "వివరాలు లేవు", "Vacant or not recorded": "ఖాళీ లేదా వివరాలు లేవు",
    "Sample": "నమూనా", "Term ended": "పదవీకాలం ముగిసింది", "Term": "పదవీకాలం",
    "Phone": "ఫోన్", "Party": "పార్టీ", "Represents": "ప్రాతినిధ్యం", "Last updated": "చివరి మార్పు",
    "What this position does": "ఈ పదవి బాధ్యత", "PIN code": "పిన్ కోడ్",
    "See everyone who represents this village": "ఈ గ్రామ ప్రతినిధులందరినీ చూడండి",
    "See everyone who represents this mandal": "ఈ మండల ప్రతినిధులందరినీ చూడండి",
    "No villages recorded yet.": "ఇంకా గ్రామాలు నమోదు కాలేదు.",
    "No districts recorded yet.": "ఇంకా జిల్లాలు నమోదు కాలేదు.",
    "About the sarpanch": "సర్పంచ్ గురించి", "About the deputy sarpanch": "ఉప సర్పంచ్ గురించి",
    "About the ward member": "వార్డు సభ్యుల గురించి", "About the MPTC": "ఎంపీటీసీ గురించి",
    "About the MPP": "ఎంపీపీ గురించి", "About the ZPTC": "జడ్పీటీసీ గురించి",
    "Achievements": "విజయాలు", "Photos": "ఫోటోలు", "Videos": "వీడియోలు",
    "Education": "విద్య", "Occupation": "వృత్తి", "Office address": "కార్యాలయ చిరునామా",
    "Website": "వెబ్‌సైట్", "Read more": "మరింత చదవండి",
    "Nothing added here yet.": "ఇక్కడ ఇంకా ఏమీ చేర్చలేదు.",
    # Search
    "Find a representative": "ప్రతినిధిని వెతకండి", "Position": "పదవి", "All positions": "అన్ని పదవులు",
    "All districts": "అన్ని జిల్లాలు", "found": "దొరికాయి", "Page": "పేజీ",
    "Nobody matches this search. Check the spelling, or remove a filter.":
        "ఫలితాలు లేవు. స్పెల్లింగ్ చూడండి, లేదా ఫిల్టర్ తీసివేయండి.",
    # Grievances
    "Your name": "మీ పేరు", "Mobile number": "మొబైల్ నంబర్",
    "What is it about?": "సమస్య దేని గురించి?", "Describe the problem": "సమస్యను వివరించండి",
    "Say where it is and since when.": "ఎక్కడ, ఎప్పటి నుంచి ఉందో చెప్పండి.",
    "Send grievance": "ఫిర్యాదు పంపండి", "Choose one": "ఒకటి ఎంచుకోండి",
    "This goes to the people who run this website, not to a government office. Your name and number are not shown publicly.":
        "ఇది ఈ వెబ్‌సైట్ నిర్వాహకులకు వెళ్తుంది, ప్రభుత్వ కార్యాలయానికి కాదు. మీ పేరు, నంబర్ బహిరంగంగా చూపించము.",
    "Drinking water": "తాగునీరు", "Roads": "రోడ్లు", "Drainage and sanitation": "డ్రైనేజీ, పారిశుద్ధ్యం",
    "Street lights": "వీధి దీపాలు", "Pensions and schemes": "పింఛన్లు, పథకాలు", "Other": "ఇతరాలు",
    "Reference number": "రిఫరెన్స్ నంబర్", "Check status": "స్థితి చూడండి",
    "Status": "స్థితి", "About": "విషయం", "Sent on": "పంపిన తేదీ", "Reply": "సమాధానం",
    "No reply yet.": "ఇంకా సమాధానం రాలేదు.",
    "No grievance has this reference number. Check it and try again.":
        "ఈ రిఫరెన్స్ నంబర్‌తో ఫిర్యాదు లేదు. సరిచూసి మళ్ళీ ప్రయత్నించండి.",
    "Received": "అందింది", "In progress": "పురోగతిలో ఉంది", "Resolved": "పరిష్కరించబడింది",
    "Closed without action": "చర్య లేకుండా ముగించబడింది",
    "Grievance sent. Write down the reference number to check it later.":
        "ఫిర్యాదు పంపబడింది. తర్వాత చూసుకోవడానికి రిఫరెన్స్ నంబర్ రాసుకోండి.",
    "Choose a district first.": "ముందుగా జిల్లాను ఎంచుకోండి.",
    "Choose your village.": "మీ గ్రామాన్ని ఎంచుకోండి.", "Enter your name.": "మీ పేరు రాయండి.",
    "Enter a 10-digit mobile number.": "10 అంకెల మొబైల్ నంబర్ రాయండి.",
    "Choose what the problem is about.": "సమస్య దేని గురించో ఎంచుకోండి.",
    "Describe the problem in 10 to 2000 characters.": "సమస్యను 10 నుంచి 2000 అక్షరాల్లో వివరించండి.",
}


def current_language():
    code = session.get("lang", "en") if has_request_context() else "en"
    return code if code in LANGUAGES else "en"


def translate(text):
    return TELUGU.get(text, text) if current_language() == "te" else text
