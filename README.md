# ClockInEDU — Automated Internship & Capstone Tracking System (OJT Manager)

**Repository:** https://github.com/JirehGemMartinez/ClockInEDU.git  
**Course / Subject:** `ICT 07: WEB DESIGN AND DEVELOPMENT`  
**Team Members:**
* **Frontend & UI/UX:** Jireh Gem Martinez (`@JirehGemMartinez`)
* **Backend & Database Architecture:** Yestin De Almero (`@Echo9090`)

---

## Overview

**ClockInEDU** is a full-stack web application designed to digitize and streamline On-the-Job Training (OJT) and senior capstone supervision. Built with an API-first **Django** backend, **MariaDB/MySQL** relational database, and a responsive **Bootstrap 5** frontend, the platform connects **Student Trainees**, **Industry Mentors**, **Faculty Advisers**, and **System Administrators** in a role-scoped workflow—from daily attendance timestamps and weekly PDF reporting to milestone grading, risk monitoring, and final academic grade release.

---

## Tech Stack

* **Backend:** Python 3.12, Django 6.1.4
* **Database:** MariaDB 10.11+ / MySQL 8.0+ (`mysqlclient`)
* **Frontend:** HTML5, CSS3 (Custom Design Tokens), Bootstrap 5.3.3, Bootstrap Icons 1.11.3, Vanilla ES6+ JavaScript, Chart.js 4.4.3
* **Architecture:** Session-authenticated REST/JSON API (`/api/auth/`, 41 endpoints) paired with Django `TemplateView` HTML shells and asynchronous `fetch()` hydration

---

## Key Features by Role

### 1. Student Trainee (`student`)
* **Live Shift Clock-In / Clock-Out:** Asynchronous attendance timestamp recording without page reloads.
* **Daily Task Logs:** Submit accomplishments and learnings linked to completed attendance shifts.
* **Weekly PDF Reports:** Upload signed weekly accomplishment PDFs (validated up to 10 MB) and track review status.
* **Milestone Deliverables:** Upload capstone/OJT milestone attachments, view attempt history, and track rubric scores.
* **Real-Time Analytics:** Live KPI counters, OJT completion progress bar, and Chart.js activity visualizations.

### 2. Industry Mentor (`industry_mentor`)
* **Verification Queues:** Approve or reject trainee clock-in/clock-out shifts and daily task logs with feedback remarks.
* **Trainee Progress & Risk Monitoring:** Search and filter assigned trainees by schedule standing (*On Track*, *Behind*, *At Risk*).
* **Workplace Evaluations:** Score trainees across attendance, technical competence, professionalism, and communication (save drafts or submit final evaluations).

### 3. Faculty Adviser (`faculty_adviser`)
* **Cohort Risk Dashboard:** Live AJAX search and risk-classification filtering across all advised placements.
* **Weekly Report & Milestone Grading:** Review weekly PDF reports, create new OJT/capstone milestones, grade student submissions, or request revisions.
* **Academic Grade Release:** Complete final academic evaluations with automated release-readiness blocker validation (verifying required hours, approved reports, milestone completion, and submitted mentor evaluations).

### 4. System Administrator (`system_admin`)
* **Platform Governance:** Monitor institutional user counts, host organizations, active placements, and security audit summaries.
* **Administrative Controls:** Full record management via the integrated Django Admin console (`/admin/`).

---

## Local demo accounts

`database_seed.sql` creates the following accounts and sample attendance, milestones, and reports.

| Role | Username | Password |
| --- | --- | --- |
| Student trainee | `test_student` | `eycrab248` |
| Industry mentor | `test_instructor` | `eycrab248` |
| Faculty adviser | `test_adviser` | `eycrab248` |
| System administrator | `test_admin` | `eycrab248` |

---

## Repository Structure

```text
ClockInEDU/
├── .gitignore
├── README.md
└── ojt-manager/
    ├── backend/
    │   ├── app/                    # Models, RBAC middleware, ownership rules, services, views & tests
    │   ├── config/                 # Django settings & URL routing
    │   ├── documentation/          # Architecture docs, phase roadmaps & API handoff contract
    │   └── manage.py
    ├── docs/                       # Supporting project documentation
    ├── static/
    │   ├── css/style.css           # Slate & Cobalt SaaS design tokens and layout overrides
    │   └── js/                     # api.js (CSRF/session wrapper) & role dashboard modules
    ├── templates/                  # base.html, login.html & 4 role dashboard templates
    ├── .env.example                # Environment variable template
    ├── .gitignore
    ├── database_seed.sql           # Pre-populated sample database dump
    ├── README.md
    └── requirements.txt            # Python package dependencies
