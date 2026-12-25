"""System roles and their permissions. Edit roles in the Super Admin → Roles page; this is the seed."""

MODULES = [
    "users", "roles", "settings", "audit", "academics", "students", "guardians", "admissions", "staff",
    "attendance", "staff_attendance", "timetable", "exams", "homework", "leave", "discipline", "fees",
    "finance", "payroll", "transport", "gps", "library", "inventory", "notices", "events", "messages",
    "reports", "medical", "website", "certificates", "gate", "discounts",
]
ACTIONS = ["read", "write", "approve", "export"]

ROLES: dict[str, dict] = {
    "super_admin": {"name": "Super Administrator", "permissions": ["*"]},
    "chairman": {"name": "Chairman", "permissions": [
        "*:read", "*:export", "reports:*", "gps:view_all", "notices:write", "events:write", "staff_checkin:approve",
        "certificates:*", "discounts:write"]},
    "director": {"name": "Founder / Director", "permissions": [
        "*:read", "*:export", "reports:*", "gps:view_all", "notices:write", "events:write", "staff_checkin:approve",
        "certificates:*", "discounts:write"]},
    "principal": {"name": "Headmaster / Principal", "permissions": [
        "academics:*", "students:*", "guardians:read", "staff:read", "attendance:*", "staff_attendance:read",
        "timetable:*", "exams:*", "staff_checkin:approve", "homework:read", "leave:*", "discipline:*", "notices:*", "events:*",
        "messages:*", "reports:read", "reports:export", "admissions:read", "transport:read", "medical:read",
        "certificates:*", "gate:*", "library:read"]},
    "accountant": {"name": "Accounts Administrator", "permissions": [
        "fees:*", "finance:*", "payroll:*", "students:read", "guardians:read", "staff:read", "academics:read",
        "reports:read", "reports:export", "staff_attendance:read"]},
    "accountant_assistant": {"name": "Accountant Assistant", "permissions": [
        "fees:read", "fees:write", "students:read", "academics:read", "reports:read"]},
    "admissions": {"name": "Admissions Administrator", "permissions": [
        "admissions:*", "students:read", "students:write", "guardians:*", "academics:read", "fees:read",
        "fees:write", "reports:read", "certificates:*"]},
    "admissions_pro": {"name": "Admissions PRO", "permissions": ["notices:read", "events:read", "messages:write"]},
    "teacher": {"name": "Teacher", "permissions": ["notices:read", "events:read", "messages:write"]},
    "student": {"name": "Student", "permissions": []},
    "parent": {"name": "Parent / Guardian", "permissions": ["messages:write"]},
    "transport_manager": {"name": "Transport Manager", "permissions": [
        "transport:*", "gps:*", "students:read", "staff:read", "academics:read", "reports:read", "reports:export"]},
    "driver": {"name": "Driver", "permissions": []},
    "attendant": {"name": "Transport Attendant", "permissions": []},
    "librarian": {"name": "Librarian", "permissions": ["library:*", "students:read", "staff:read"]},
    "hr": {"name": "HR Administrator", "permissions": [
        "staff:*", "staff_attendance:*", "leave:*", "payroll:*", "academics:read", "reports:read"]},
    "receptionist": {"name": "Receptionist", "permissions": [
        "admissions:read", "admissions:write", "students:read", "guardians:read", "staff:read", "academics:read", "notices:read",
        "events:read", "gate:*", "certificates:read", "certificates:write", "messages:write"]},
    "nurse": {"name": "School Nurse", "permissions": ["students:read", "medical:*"]},
    "support_staff": {"name": "Support Staff", "permissions": ["notices:read", "events:read"]},
    "watchman": {"name": "Watchman / Security", "permissions": ["notices:read", "events:read", "gate:read", "gate:write"]},
    "iit_admin": {"name": "IIT Foundation Administrator", "permissions": [
        "academics:read", "students:read", "guardians:read", "staff:read", "attendance:read", "timetable:read", "exams:read",
        "exams:write", "homework:read", "fees:read", "reports:read", "notices:read", "notices:write", "events:read", "messages:write"]},
    "it_admin": {"name": "IT Administrator", "permissions": ["users:*", "roles:read", "settings:*", "audit:read"]},
}

# Which roles may be obtained via self-registration (always requiring verification/approval)
SELF_REGISTER_ROLES = {"parent", "student", "teacher", "staff", "driver", "attendant"}
PRIVILEGED_ROLES = {"super_admin", "chairman", "director", "principal", "accountant", "it_admin", "hr"}
