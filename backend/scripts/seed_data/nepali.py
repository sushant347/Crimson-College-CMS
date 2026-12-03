"""
Nepali context for the generated records.

Names, districts, phone prefixes, campus locations and the wording of notices,
complaints and events — everything that makes a row read like Crimson College
of Technology in Butwal rather than like `user_0417@example.com`.

Two deliberate choices:

* **Nobody real appears here.** The college publishes the names of its actual
  department heads. They are not used. Every person in the dataset is assembled
  from the name pools below, because attaching invented conduct — a rejected
  action in an audit trail, a complaint left unresolved — to a real, named
  member of staff is not something a demonstration dataset should do.

* **The surnames span the country's communities.** Bahun-Chhetri, Newar,
  Gurung, Magar, Tamang, Rai, Limbu, Tharu and Madhesi names all appear,
  roughly in the proportion a Rupandehi college roll would show. A dataset of
  fifty Sharmas would not look like Butwal.
"""

from __future__ import annotations

from typing import Final, Sequence

# ═════════════════════════════════════════════════════════════════════════════
#  NAMES
# ═════════════════════════════════════════════════════════════════════════════
MALE_NAMES: Final[Sequence[str]] = (
    "Aakash", "Abhishek", "Amrit", "Anil", "Anish", "Arjun", "Ashish", "Aayush",
    "Basanta", "Bibek", "Bijay", "Binod", "Bishal", "Bhuwan", "Chandra",
    "Deepak", "Dipesh", "Dinesh", "Gaurav", "Ghanashyam", "Govinda", "Hari",
    "Hemanta", "Ishwor", "Jeevan", "Kamal", "Keshav", "Kiran", "Krishna",
    "Kushal", "Lokendra", "Madan", "Mahesh", "Manish", "Milan", "Mohan",
    "Nabin", "Narayan", "Nischal", "Nishan", "Padam", "Pawan", "Prabin",
    "Prakash", "Pramod", "Prasanna", "Pratik", "Prem", "Rabin", "Rajan",
    "Rajesh", "Rakesh", "Ram", "Ramesh", "Ranjan", "Rabindra", "Rohan",
    "Roshan", "Sabin", "Sagar", "Sajan", "Samir", "Sandesh", "Sandip",
    "Sanjay", "Santosh", "Saroj", "Shiva", "Shyam", "Subash", "Sudip",
    "Sujan", "Sumit", "Sunil", "Suraj", "Surendra", "Sushant", "Tara",
    "Tek", "Uddhav", "Ujjwal", "Umesh", "Utsav", "Yubaraj", "Yogesh",
)

FEMALE_NAMES: Final[Sequence[str]] = (
    "Aarati", "Alina", "Amita", "Anjali", "Anita", "Anusha", "Apsara",
    "Archana", "Asmita", "Barsha", "Bhawana", "Bimala", "Binita", "Deepa",
    "Dikshya", "Durga", "Gita", "Grishma", "Indira", "Ishwori", "Jamuna",
    "Januka", "Kabita", "Kalpana", "Kamana", "Karuna", "Khushbu", "Kopila",
    "Kritika", "Laxmi", "Manisha", "Mausami", "Meena", "Melina", "Muskan",
    "Nabina", "Nirmala", "Nisha", "Pabitra", "Parbati", "Pooja", "Prabina",
    "Pramila", "Pranisha", "Prasamsa", "Pratima", "Prerana", "Priya", "Punam",
    "Rachana", "Radha", "Rajina", "Rakshya", "Rashmi", "Rekha", "Renuka",
    "Rojina", "Roshani", "Sabina", "Sadikshya", "Sajina", "Samjhana",
    "Sangita", "Sanjana", "Santoshi", "Sapana", "Saraswati", "Sarita",
    "Shanti", "Sharmila", "Shobha", "Shreya", "Sirjana", "Smriti", "Sneha",
    "Sobita", "Srijana", "Sudha", "Sujata", "Sumitra", "Sunita", "Susmita",
    "Yamuna", "Yasoda",
)

# Weighted by how common they are on a Rupandehi roll — the hill communities of
# Lumbini plus the Tarai families of Rupandehi and Kapilvastu.
SURNAMES: Final[Sequence[str]] = (
    # Bahun / Chhetri — the largest single block
    "Acharya", "Adhikari", "Aryal", "Baral", "Basnet", "Basyal", "Bhandari",
    "Bhattarai", "Bhusal", "Bista", "Chalise", "Dahal", "Devkota", "Dhakal",
    "Dhungana", "Gautam", "Ghimire", "Giri", "Humagain", "Kandel", "Karki",
    "Khadka", "Khanal", "Khatri", "Koirala", "Lamichhane", "Mainali", "Nepal",
    "Neupane", "Ojha", "Pandey", "Pant", "Panthi", "Parajuli", "Paudel",
    "Pokharel", "Poudel", "Regmi", "Rijal", "Sapkota", "Sharma", "Silwal",
    "Subedi", "Thapa", "Timilsina", "Tiwari", "Upadhyay", "Wagle",
    # Newar
    "Joshi", "Maharjan", "Malla", "Pradhan", "Shakya", "Shrestha", "Tuladhar",
    # Janajati — Gurung, Magar, Tamang, Rai, Limbu, Sherpa
    "Gurung", "Magar", "Tamang", "Rai", "Limbu", "Sherpa", "Thakali", "Pun",
    "Ale", "Bhujel", "Rana Magar",
    # Tarai — Tharu and Madhesi families of Rupandehi and Kapilvastu
    "Chaudhary", "Tharu", "Yadav", "Kurmi", "Patel", "Gupta", "Shah",
    "Kushwaha", "Mahato", "Sah", "Barai", "Lodh",
    # Dalit surnames, present on any real roll
    "Bishwakarma", "Nepali", "Pariyar", "Sunar", "Sarki",
)

# Middle names are gendered in Nepali usage — Kumar and Bahadur are men's,
# Kumari and Devi are women's. Keeping two lists avoids assembling a
# "Sudip Kumari Baral", which reads wrong to anyone who would be looking.
MALE_MIDDLE_NAMES: Final[Sequence[str]] = (
    "Kumar", "Prasad", "Bahadur", "Raj", "Man", "Prakash",
)
FEMALE_MIDDLE_NAMES: Final[Sequence[str]] = (
    "Kumari", "Devi", "Maya", "Laxmi", "Rani",
)


# ═════════════════════════════════════════════════════════════════════════════
#  PLACES
# ═════════════════════════════════════════════════════════════════════════════
COLLEGE_CITY: Final[str] = "Butwal"
COLLEGE_ADDRESS: Final[str] = "Devinagar, Butwal-11, Rupandehi, Lumbini"

# Where students commute from. Rupandehi first, then the rest of Lumbini
# Province, then the handful who moved for the course.
HOME_TOWNS: Final[Sequence[str]] = (
    # Rupandehi — most of the roll
    "Butwal", "Tilottama", "Devinagar", "Manigram", "Siddharthanagar",
    "Bhairahawa", "Sainamaina", "Lumbini Sanskritik", "Sunwal", "Kotihawa",
    "Parroha", "Semlar", "Motipur",
    # Lumbini Province
    "Taulihawa", "Kapilvastu", "Ramgram", "Bardaghat", "Parasi", "Tansen",
    "Palpa", "Sandhikharka", "Ghorahi", "Tulsipur", "Nepalgunj", "Gulariya",
    "Sandhikharka", "Rolpa", "Pyuthan", "Baglung",
    # Further afield
    "Pokhara", "Kathmandu", "Bharatpur", "Chitwan", "Syangja", "Tanahun",
    "Dang", "Banke", "Bardiya", "Myagdi", "Parbat", "Arghakhanchi",
)

DISTRICTS: Final[Sequence[str]] = (
    "Rupandehi", "Kapilvastu", "Nawalparasi", "Palpa", "Gulmi", "Arghakhanchi",
    "Pyuthan", "Rolpa", "Dang", "Banke", "Bardiya", "Syangja", "Kaski",
    "Chitwan", "Tanahun", "Baglung", "Parbat", "Myagdi",
)

# Nepal's mobile ranges: Nepal Telecom 984–986, Ncell 980–982, Smart Cell 988.
PHONE_PREFIXES: Final[Sequence[str]] = (
    "984", "985", "986", "980", "981", "982", "988",
)


# ═════════════════════════════════════════════════════════════════════════════
#  CAMPUS
# ═════════════════════════════════════════════════════════════════════════════
# Rooms are allocated from these blocks, so a timetable clash is a real clash.
LECTURE_ROOMS: Final[Sequence[str]] = tuple(
    [f"Block A - {n}" for n in range(101, 113)]
    + [f"Block B - {n}" for n in range(201, 213)]
    + [f"Block C - {n}" for n in range(301, 311)]
    + [f"Block D - {n}" for n in range(401, 407)]
)

SPECIAL_ROOMS: Final[Sequence[str]] = (
    "Computer Lab A", "Computer Lab B", "Computer Lab C",
    "Pharmaceutics Lab", "Pharmaceutical Chemistry Lab", "Pharmacognosy Lab",
    "Microbiology Lab", "Biochemistry Lab", "Hematology Lab", "Pathology Lab",
    "Nursing Skill Lab", "Midwifery Lab", "Anatomy Museum",
    "Public Health Field Unit", "Language Lab",
)

VENUES: Final[Sequence[str]] = (
    "Main Auditorium", "CCT Seminar Hall", "Open Ground", "Basketball Court",
    "Central Library Hall", "Cafeteria Block", "Conference Room",
    "Computer Lab Block B", "Nursing Demonstration Hall", "College Premises",
)

TIME_SLOTS: Final[Sequence[str]] = (
    "07:00 - 08:00", "08:00 - 09:00", "09:00 - 10:00",
    "10:15 - 11:15", "11:15 - 12:15", "12:15 - 13:15",
)


# ═════════════════════════════════════════════════════════════════════════════
#  EVENTS
# ═════════════════════════════════════════════════════════════════════════════
# (title, venue, capacity, days from today, description)
# Negative day offsets are events that have already happened, so the check-in
# figures and the turnout pie chart have history to draw.
EVENTS: Final[Sequence[tuple]] = (
    ("Crimson Tech Fest 2026", "Main Auditorium", 400, 21,
     "Two days of project exhibition, coding contest and a startup pitch, "
     "hosted by the BCSIT and BCA departments."),
    ("Inter-College Hackathon", "Computer Lab Block B", 90, 12,
     "A 24-hour build sprint open to teams of three from any affiliated "
     "college of Pokhara University."),
    ("Free Health Camp, Tilottama", "College Premises", 250, 9,
     "General check-up, blood grouping and blood pressure screening run by "
     "B.Sc. Nursing, BPH and B.Sc.MLT students for the surrounding wards."),
    ("Blood Donation Programme", "CCT Seminar Hall", 180, 6,
     "In coordination with the Nepal Red Cross Society, Rupandehi chapter."),
    ("Career and Job Fair 2026", "Main Auditorium", 350, 30,
     "Employers from Butwal, Bhairahawa and Kathmandu meet final-semester "
     "students of every programme."),
    ("Pharmacy Awareness Week", "Cafeteria Block", 150, 17,
     "Rational drug use, antibiotic resistance and a dispensing "
     "demonstration, organised by the B.Pharm department."),
    ("World Nurses Day Celebration", "Nursing Demonstration Hall", 120, -8,
     "Lamp-lighting ceremony and oath-taking for the first-year B.Sc. "
     "Nursing and BNS batches."),
    ("Saraswati Puja", "College Premises", 500, -34,
     "The annual Basanta Panchami observance, organised by the student union."),
    ("Annual Sports Week", "Open Ground", 400, -20,
     "Futsal, volleyball, badminton and athletics between the eight "
     "departments."),
    ("Orientation, New Batch", "Main Auditorium", 300, -47,
     "Programme structure, attendance rules and campus facilities for the "
     "newly admitted first-semester students."),
    ("Research Methodology Workshop", "Conference Room", 60, -13,
     "A one-day clinic on proposal writing and referencing for seventh and "
     "eighth semester students."),
    ("Public Health Field Symposium", "CCT Seminar Hall", 100, -26,
     "BPH students present the findings of their residential field practice "
     "in the Rupandehi wards."),
    ("Alumni Meet 2026", "Main Auditorium", 220, -55,
     "Graduates of the last ten batches return to talk about where the "
     "degree took them."),
    ("Dashain Tika Gathering", "Cafeteria Block", 200, -62,
     "The staff and student gathering held before the Dashain break."),
)


# ═════════════════════════════════════════════════════════════════════════════
#  COMPLAINTS
# ═════════════════════════════════════════════════════════════════════════════
# (category, title, description) — the grievances a Butwal campus actually
# receives, spread across every category the system defines.
COMPLAINTS: Final[Sequence[tuple]] = (
    ("Infrastructure", "Projector not working in Block B - 204",
     "The projector switches off ten minutes into every lecture. It has been "
     "reported to the lab assistant twice already."),
    ("Infrastructure", "Fans not working on the third floor",
     "Three of the four ceiling fans in Block C - 302 have been dead since "
     "the start of the semester. The room is unusable in the afternoon slot."),
    ("Infrastructure", "Broken chairs in Computer Lab A",
     "At least six chairs have broken backrests and one has a loose leg."),
    ("Infrastructure", "Water leaking near the Block A staircase",
     "Water collects on the landing every morning and the floor is slippery."),
    ("Infrastructure", "Poor lighting in the Pharmaceutics Lab",
     "Two tube lights have failed, which makes reading burette markings "
     "difficult during the practical."),
    ("Canteen", "Canteen hygiene concern",
     "Tables are not wiped between the two lunch shifts and the plates are "
     "often still wet when handed over."),
    ("Canteen", "Price list not displayed",
     "The canteen has stopped displaying the rate list and prices differ "
     "from one day to the next."),
    ("Canteen", "Long queue during the 12:15 break",
     "There is only one counter open at the busiest hour and the queue eats "
     "most of the break."),
    ("Library", "Reference books unavailable",
     "The prescribed Data Structures reference has only two copies for the "
     "whole BCSIT batch."),
    ("Library", "Library too noisy during study hours",
     "Group discussions are happening inside the reading hall rather than in "
     "the discussion room."),
    ("Library", "Journal access has expired",
     "The online journal subscription the B.Pharm dissertation work depends "
     "on is showing as expired."),
    ("Academic", "Class schedule clash for fourth semester",
     "Two fourth-semester subjects have been placed in the same Tuesday "
     "10:15 slot and we cannot attend both."),
    ("Academic", "Practical classes falling behind",
     "The Microbiology practical is four sessions behind the theory syllabus "
     "with the internal examination three weeks away."),
    ("Academic", "Internal marks not published",
     "The first internal marks for two subjects have still not been "
     "published on the portal."),
    ("Academic", "Substitute teacher not arranged",
     "The subject teacher has been on leave for two weeks and no substitute "
     "has taken the classes."),
    ("Hostel", "Water supply interruption in the hostel",
     "The hostel block loses water between six and nine every morning, which "
     "is exactly when we need it."),
    ("Hostel", "Wi-Fi not reaching the upper floor",
     "The signal does not reach the third-floor rooms of the hostel at all."),
    ("Hostel", "Hostel mess menu repeats",
     "The same menu repeats four days a week and there is no vegetarian "
     "option on two of them."),
    ("Administration", "Delay in transcript issuance",
     "The transcript request has been pending for over three weeks and the "
     "scholarship deadline is approaching."),
    ("Administration", "Fee receipt not issued",
     "The semester fee was paid by bank voucher but no receipt has been "
     "entered against the roll number."),
    ("Administration", "Registration card not received",
     "The Pokhara University registration card has not arrived for several "
     "students of the batch."),
    ("Other", "Insufficient two-wheeler parking",
     "The parking area is full before nine and bikes are being left along "
     "the approach road."),
    ("Other", "No drinking water on the fourth floor",
     "The water filter on the fourth floor has been out of service for a "
     "month."),
    ("Other", "Notice board not updated",
     "Examination notices are being circulated on social media but the "
     "physical board still shows last month's notice."),
)

RESOLUTION_NOTES: Final[Sequence[str]] = (
    "Inspected by the maintenance team and repaired on site.",
    "Replacement ordered from the supplier in Butwal and fitted the same week.",
    "Raised with the department head; the timetable has been corrected.",
    "Discussed with the canteen contractor, who has agreed to the change.",
    "Additional copies have been added to the library stock.",
    "The hostel warden has arranged an alternative supply.",
    "Forwarded to the administration section; the document has been issued.",
    "Verified with the accounts section and the receipt has been entered.",
    "The subject teacher has scheduled extra classes to cover the backlog.",
    "Resolved after a site visit; the student has confirmed the fix.",
)


# ═════════════════════════════════════════════════════════════════════════════
#  NOTICES
# ═════════════════════════════════════════════════════════════════════════════
# (title, body, target_role or None, target_dept or None, is_pinned)
# `None` in either target column means "everyone", which is how the notice
# router reads it.
GENERAL_NOTICES: Final[Sequence[tuple]] = (
    ("Second Internal Examination Schedule",
     "The second internal examination begins on the 12th of this month. The "
     "detailed timetable is on the department notice board and on the portal. "
     "Students must carry their college identity card to every paper.",
     None, None, True),
    ("Pokhara University Semester Examination Form",
     "Examination forms for the running semester must be submitted to the "
     "administration section within seven days. Late submission carries the "
     "fine fixed by Pokhara University.", None, None, True),
    ("Library Timings Extended",
     "The central library will remain open until 7:00 PM through the "
     "examination period, including Saturdays.", None, None, False),
    ("Attendance Requirement",
     "Students below 75% attendance in any subject will not be permitted to "
     "sit that subject's semester examination. Check your attendance on the "
     "portal and speak to your subject teacher before the deadline.",
     "Student", None, True),
    ("Dashain and Tihar Break",
     "The college will remain closed for the festival break. Classes resume "
     "on the first working day after the holiday as per the academic "
     "calendar.", None, None, False),
    ("Fee Payment for the Running Semester",
     "The semester fee is payable at the accounts section or by bank voucher. "
     "Please retain the receipt; admit cards are issued against it.",
     "Student", None, False),
    ("Scholarship Applications Open",
     "Applications for the merit and need-based scholarship are open to "
     "students of all programmes. Forms are available at the administration "
     "section.", "Student", None, False),
    ("Faculty Meeting",
     "A meeting of all teaching staff is scheduled for Friday at 3:00 PM in "
     "the conference room. Semester results and the revised academic calendar "
     "are on the agenda.", "Teacher", None, False),
    ("Marks Entry Deadline",
     "Internal marks for the running semester must be entered on the portal "
     "before the end of the month. Entries remain as drafts until the "
     "department head publishes them.", "Teacher", None, True),
    ("Identity Card Renewal",
     "Students who have not collected the renewed identity card should report "
     "to the administration section with one passport photograph.",
     "Student", None, False),
    ("Blood Donation Programme",
     "The Nepal Red Cross Society, Rupandehi, will run a donation camp on "
     "campus. Donors should have eaten and should not have donated within "
     "the last three months.", None, None, False),
    ("Anti-Ragging Notice",
     "Ragging in any form is prohibited on campus and in the hostel. "
     "Complaints may be filed through the portal and are treated "
     "confidentially.", None, None, True),
)

# (title template, body template, target_dept) — one set per programme, so the
# department filter on the notice board has something to filter.
DEPARTMENT_NOTICES: Final[Sequence[tuple]] = (
    ("Project Proposal Submission — {dept}",
     "Final semester {dept} students must submit their project proposal to "
     "the department head before the end of this month. The proposal format "
     "is on the portal.", "{dept}"),
    ("{dept} Departmental Meeting with Students",
     "The {dept} department will meet its students on Wednesday at 2:00 PM to "
     "discuss the running semester, laboratory hours and the examination "
     "schedule.", "{dept}"),
    ("Industry and Field Visit — {dept}",
     "A field visit is being arranged for {dept} students. Names should be "
     "registered with the class representative within three days.", "{dept}"),
)


# ═════════════════════════════════════════════════════════════════════════════
#  LOST AND FOUND
# ═════════════════════════════════════════════════════════════════════════════
# (type, title, category, description, location)
# The first two entries are a deliberate pair: a loss report and a matching
# find, so the matching engine has a real hit to score rather than only noise.
LOST_FOUND: Final[Sequence[tuple]] = (
    ("Lost", "Black Casio scientific calculator", "Electronics",
     "Casio fx-991ES, black, lost near the Block A third-floor stairwell "
     "after the DBMS class.", "Block A"),
    ("Found", "Casio calculator, black", "Electronics",
     "Found a black Casio scientific calculator on the stairwell landing. "
     "Kept at the reception desk.", "Block A"),
    ("Lost", "College identity card", "Documents",
     "Identity card in the name of a fifth-semester student, lost somewhere "
     "between the library and the canteen.", "Central Library"),
    ("Found", "Blue steel water bottle", "Personal",
     "Left on a canteen table during the second lunch shift.", "Cafeteria"),
    ("Found", "Set of keys with a red keyring", "Personal",
     "Three keys on a red plastic keyring, found in the two-wheeler parking "
     "near the main gate.", "Parking Area"),
    ("Lost", "Grey hooded sweatshirt", "Clothing",
     "Left on a chair in the seminar hall after the research workshop.",
     "CCT Seminar Hall"),
    ("Lost", "Laboratory record book", "Stationery",
     "Microbiology practical record book with the name written inside the "
     "front cover.", "Microbiology Lab"),
    ("Found", "Spectacles in a brown case", "Personal",
     "Brown hard case with black-framed spectacles, found in Block C - 305.",
     "Block C"),
    ("Lost", "Bike key with a Pulsar tag", "Personal",
     "Single key with a Pulsar tag, lost between the gate and the ground.",
     "Open Ground"),
    ("Found", "Nursing skill lab apron", "Clothing",
     "White apron with a name tag, left in the demonstration hall.",
     "Nursing Demonstration Hall"),
    ("Lost", "Wireless earbuds, white case", "Electronics",
     "White charging case, lost during the sports week.", "Open Ground"),
    ("Found", "Pharmacology textbook", "Books",
     "Tripathi's Essentials of Medical Pharmacology, found in the reading "
     "hall with no name inside.", "Central Library"),
    ("Lost", "Umbrella, dark blue", "Personal",
     "Folding umbrella left at the entrance during the afternoon rain.",
     "Block B"),
    ("Found", "Student wallet with no cash", "Personal",
     "Small brown wallet containing an identity card and bus pass only.",
     "Cafeteria"),
    ("Lost", "Scientific notebook, spiral bound", "Stationery",
     "Spiral notebook with Biostatistics notes for the coming internal.",
     "Block D"),
)


# ═════════════════════════════════════════════════════════════════════════════
#  ASSIGNMENTS
# ═════════════════════════════════════════════════════════════════════════════
ASSIGNMENT_TITLES: Final[Sequence[str]] = (
    "Unit {unit} — Written Assignment",
    "Lab Report {unit}",
    "Case Study {unit}",
    "Tutorial Sheet {unit}",
    "Term Paper — Unit {unit}",
    "Practical Record {unit}",
    "Group Presentation {unit}",
    "Literature Review {unit}",
    "Problem Set {unit}",
    "Field Report {unit}",
)

ASSIGNMENT_BRIEF: Final[str] = (
    "Submit a typed report through the portal before the due date. Late "
    "submissions are accepted only with the subject teacher's approval and "
    "carry a deduction."
)
