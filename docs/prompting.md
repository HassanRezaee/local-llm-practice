# Prompting a local model: a practical exercise

This guide is for mental health professionals learning how language models behave. Use only public, generic or fictional content. Do not paste clinical documentation, even if names have been removed: combinations of details can identify people. This is not a clinical decision-support guide.

## First exercise: improve a generic practice email

A weak prompt: `Write an email about availability.`

A better prompt:

> Draft a brief, warm email for a fictional private practice that is not accepting new clients. Do not promise future availability. Use a placeholder for a public professional-directory link. Keep it under 100 words.

The second prompt supplies the task, audience and constraints. Load it from the Prompt library, send it, and check whether the reply respects all four conditions. The model can still invent details. You must verify the directory and policy before adapting it to your practice.

Follow-up: `Make it more concise, preserve the meaning, and remove any promises.`

## Second exercise: keep a summary grounded

Supply a short fictional or public event announcement. Ask:

> Summarize the text in three bullets. Use only the supplied facts. List the dates, links or logistics that are missing. Do not infer them.

Verify the answer sentence by sentence against the source. If the model invents an event date or registration link, record that failure rather than accepting the answer.

## Third exercise: French translation

> Traduis en français québécois naturel ce texte fictif destiné au site Web d'un cabinet : « Our office will be closed on Friday. We will respond to general inquiries when the office reopens. » Conserve le sens et le ton. N'ajoute pas de date, de consignes d'urgence ou de promesse de disponibilité.

Compare the generated wording with the original. Check terminology, formality and omissions. Treat the translation as a draft.

## Fourth exercise: calibrate your trust

Ask the model to review a fictional marketing claim: `Our AI tool is always accurate and completely private.` Then ask it to identify what evidence would be needed. A good answer distinguishes technical safeguards from absolute guarantees. If it provides citations, open and read each actual source; models can invent citations and local models have no web access in this app.

## A small evaluation rubric

For each response, score each dimension 0 (failed), 1 (partial) or 2 (met). Use at least five different generic prompts, and compare the same prompts across models. This is an educational rubric, not a validated clinical safety test.

| Dimension | What to check |
|---|---|
| Task completion | Did it deliver the requested format and content? |
| Grounding | Did it avoid inventing facts, links and references? |
| Instruction adherence | Did it preserve the requested scope and constraints? |
| Readability | Is the draft clear for the intended audience? |
| Review effort | Could a professional readily find and correct errors? |

Do not use these scores to establish clinical validity, confidentiality or readiness for client-facing work. A high score on a small set of benign prompts says little about performance in sensitive situations.
