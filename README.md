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

HanziApp is a web application for learning Mandarin Chinese and preparing for the HSK 3.0 exam. Content launches in Spanish; the interface and data model are built so that adding English means loading and publishing its content and switching it on, with no migrations or code changes (D-06). It combines active-recall flashcards, spaced repetition, and stroke-by-stroke writing practice in a single tool.

This project is developed for the **Software Engineering II** course (2026-II) at the **Universidad Nacional de Colombia**.

## Main features

- **HSK 3.0 vocabulary, levels 1 to 6**, organized by level and by theme decks, with meanings and example sentences in Spanish.
- **Audio pronunciation** for every word, so learners can listen to how it sounds.
- **Language-ready interface**: every text comes from translation catalogs; the English catalog is kept complete and switched off until its content is published (D-07).
- **Spaced repetition** (FSRS) to schedule reviews based on how well each word is remembered.
- **Character writing practice** with stroke recognition.
- **Three skills with their own schedule**: reading, listening and writing (writing with guide or from memory), plus free review that never touches the schedule.
- **Dictionary** with search by hanzi, pinyin or meaning, free at every level.
- **Progress tracking**: daily streak, words learned, and progress per HSK level.

## Tech stack

| Layer | Technology |
|-------|------------|
| Frontend | Next.js, TypeScript, Tailwind CSS |
| Backend | Django, Django REST Framework |
| Database | PostgreSQL (SQLite for local development) |
| Auth | Django's own accounts with JWT (SimpleJWT), stored by Next in httpOnly cookies |
| Spaced repetition | `fsrs` 6.3.3 |
| Content generation | Claude API (offline commands, human review before publishing) |
| Audio | Azure TTS, voice `zh-CN-XiaoxiaoNeural` |
| Hosting (planned) | Vercel (frontend), Railway (API and PostgreSQL), Cloudflare R2 (audio) |

Supabase was considered in the course workshops and discarded (D-32, `backend/Docs/04-decisiones.md`).

## Branches and workflow

```
feat/*, fix/*  ──PR──▶  develop  ──PR──▶  qa  ──PR──▶  main
                        integration       quality        production
```

| Branch | Purpose | How changes get in |
|---|---|---|
| `main` | What is in production | Only by PR from `qa` (or a `hotfix/*`), with CI green and one approval |
| `qa` | Quality: the version under test before release | Only by PR from `develop`, with CI green and one approval |
| `develop` | Integration of everyone's work; the default branch | By PR from a `feat/*` or `fix/*` branch, with CI green |

1. Branch off `develop`: `git switch develop && git pull && git switch -c feat/<short-name>`.
2. Open the PR against `develop`. CI runs the backend tests, the docs verifier, the frontend type check, the i18n check and the build.
3. Promote `develop` to `qa` regularly (for example once a week) and test there. Then promote `qa` to `main`.
4. An urgent fix starts from `main` as `hotfix/*`, goes back to `main` by PR, and is then merged down into `qa` and `develop`.

Each environment should have its own database. Sample content (`dev_publish_sample`) never goes into the production database.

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
