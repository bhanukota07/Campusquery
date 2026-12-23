# Raghu Complete College Knowledge Base

**Prepared:** 22 December 2026  
**FAQ records:** 132  
**Purpose:** College information chatbot / RAG dataset for hackathon use.

## Structure
- `data/college_profile.json` — structured profile, contacts, programmes, fees, hostel, transport, infrastructure, placements and student life.
- `data/raghu_faqs.json` — 132 chatbot-ready FAQ records with category, source IDs and verification status.
- `data/raghu_faqs.csv` — same FAQ dataset in spreadsheet format.
- `data/sources.json` — source register.
- `docs/chatbot_prompt.md` — recommended system prompt and answer policy.
- `sources/verification_and_gaps.md` — caveats, data conflicts and missing records.

## Important RIT identity clarification
The institutional DPR says Raghu Institute of Technology (RIT) merged with Raghu Engineering College from AY 2023-24 and operates as one unit. The current public website is branded Raghu Engineering College. Historical RIT records and current REC pages must not be mixed without labelling their date and context.

## Data quality
This is a source-backed public-information dataset, not a claim that every possible college record has been obtained. Dynamic details are marked as needing confirmation. Never invent faculty, fees, route timings, current intake, cutoff, package or policies.

## Loading into a chatbot
1. Load `college_profile.json` as metadata/context.
2. Parse `raghu_faqs.json` into one document per FAQ.
3. Store question + answer + category + source IDs as searchable text and metadata.
4. Retrieve the most relevant FAQ(s) for each user question.
5. Answer only from retrieved records; if missing, say the data is not verified and link the official source.
6. Display the source URL or official page name with factual answers.
