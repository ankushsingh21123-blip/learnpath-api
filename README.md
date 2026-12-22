# LearnPath API

A small Flask + SQLite service that tracks a child's answers by topic and recommends what to practise next and at what difficulty.

Built for a Python Development internship application. Built with substantial AI assistance. All data is synthetic.

## How it works
- Mastery per topic is a smoothed accuracy estimate: a Beta(1,1) prior plus each answer, with older answers weighted by 0.9 per step so recent answers count more.
- `GET /api/learners/<id>/next` picks untried or least-practised topics first, then the weakest topic. Difficulty is easy below 0.5 mastery (or under 3 answers), medium below 0.8, hard above.

## Endpoints
- `POST /api/learners` `{"name": "Mira", "age": 6}`
- `POST /api/learners/<id>/answers` `{"topic": "shapes", "correct": true}`
- `GET /api/learners/<id>/progress`
- `GET /api/learners/<id>/next`
- `GET /api/health`

## Run and test
```
pip install -r requirements.txt
python -m unittest discover -s tests -t .
```
9 tests cover validation, 404s, mastery updates, recency weighting, topic selection and difficulty.

## Deploy
Vercel Python runtime via `api/index.py`. The SQLite file lives in `/tmp` (set `DB_PATH` to change it), so data on the serverless deployment is demo-only and can reset.

## Check the demo

[Open the service health check](https://learnpath-api.vercel.app/api/health). Use fictional examples only. The hosted database is temporary.

Learner and answer requests must be JSON objects. Use a fictional name and an integer age from 3 to 12.
