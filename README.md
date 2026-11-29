<p align="center">
  <img src="./LOGOHANZIFINAL.png" alt="HanziApp logo" width="220">
</p>

<h1 align="center">HanziApp</h1>

<p align="center">
  Learn HSK 3.0 vocabulary (levels 1 to 6) with spaced repetition and real character-writing practice.
</p>

---

## Repository structure

| Folder | What it is |
|---|---|
| [`backend/`](backend/) | Django API (modular monolith). Start with [`backend/README.md`](backend/README.md) |
| [`backend/Docs/`](backend/Docs/) | Product documentation in Spanish, the single source of truth: vision, rules, decisions, user stories with their tests, architecture and API contract. Start with [`00-indice.md`](backend/Docs/00-indice.md) |
| [`frontend/`](frontend/) | Next.js app for students. See [`frontend/README.md`](frontend/README.md) |
| `Workshop-1/`, `Workshop-2/` | Course deliverables, kept as history. Where they disagree with `backend/Docs/`, the docs win |

## About

HanziApp is a web application for learning Mandarin Chinese and preparing for the HSK 3.0 exam. It is designed for both Spanish and English speakers, with language selection available from the start, and combines active-recall flashcards, spaced repetition, and stroke-by-stroke writing practice in a single tool.

This project is developed for the **Software Engineering II** course (2026-II) at the **Universidad Nacional de Colombia**.

## Main features

- **HSK 3.0 vocabulary, levels 1 to 6**, organized by level and category, with meanings and example sentences in Spanish or English.
- **Audio pronunciation** for every word, so learners can listen to how it sounds.
- **Bilingual interface**: Spanish and English, selectable from the first use.
- **Spaced repetition** (FSRS) to schedule reviews based on how well each word is remembered.
- **Character writing practice** with stroke recognition.
- **Multiple study modes**: reading and translating, writing, listening, view-only, and reviewing mistakes.
- **Dictionary** with search by hanzi, pinyin, or Spanish/English.
- **Progress tracking**: daily streak, words learned, and progress per HSK level.

## Tech stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js, TypeScript, Tailwind CSS |
| Backend | Django, Django REST Framework |
| Database & auth | Supabase (PostgreSQL) |
| Spaced repetition | py-fsrs |

## Project documentation

| Deliverable | Contents |
|-------------|----------|
| [Workshop 1](./Workshop-1) | Scope and objectives: functional and non-functional requirements, user stories with acceptance criteria, and user story map |
| [Workshop 2](./Workshop-2) | System domain, CRC cards, class diagram, relational database model, and mockups |

## Team

| Name |
|------|
| Juan Pablo Zuluaga Galindo |
| Camilo Andrés Salinas Cuervo |
| Daniel Santiago Rincón Santofimio |
| Nicolás Fuentes Ramos |
| Luis Alejandro Sanchez Moreno |

**Course:** Software Engineering II, 2026-II — Universidad Nacional de Colombia
**Instructor:** Eng. Liliana Marcela Olarte, M.Sc.
