from __future__ import annotations

"""Original, concise public-knowledge Markdown study guides users can optionally import
into their own library via a real ingestion pipeline run (never auto-faked as user data)."""

STARTER_BOOKS = [
    {
        "filename": "building_durable_habits_guide.md",
        "title": "Building Durable Habits",
        "author": "BookMentor Study Edition",
        "category": "Psychology & Habits",
        "description": "A structured study guide on behavioral psychology, the habit loop, identity-based change, environment design, and compounding routines.",
        "content": """# Building Durable Habits

## Chapter 1: The Compounding Math of Small Habits
Sustainable behavior change rarely stems from dramatic one-time transformations. Small daily actions compound over months into disproportionate results, much like compound interest in finance. Improving a single routine by a modest margin each day produces a dramatically different trajectory over a year than chasing occasional breakthroughs.

When people abandon habits, the problem is usually not lack of ambition; it is a fragile system. Goals define a destination, whereas systems define the repeatable process that moves you toward that destination. Focusing on systems lowers friction and keeps progress steady even during stressful weeks.

## Chapter 2: Identity-Based Habit Formation
Durable habits are anchored in identity rather than isolated outcomes. Instead of saying "I want to read more books," an identity-based frame states "I am a deliberate learner who reads every day." Every completed reading session serves as a small vote reinforcing that self-image.

Behavior and identity form a bidirectional feedback loop. Beliefs shape actions, and repeated actions generate real evidence that updates beliefs. Over time, identity-based habits require less willpower because acting consistently feels natural.

## Chapter 3: The Four-Stage Habit Loop
Behavioral science describes habit execution as a four-stage feedback loop: cue, craving, response, and reward. The cue triggers attention toward a potential opportunity. The craving provides motivational energy. The response is the actual action performed, and the reward satisfies the craving while teaching the brain which cues merit attention in the future.

To build a constructive habit, make the cue obvious, the craving attractive, the response easy, and the reward satisfying. To break an unproductive habit, invert all four levers: make the cue invisible, the craving unattractive, the response difficult, and the reward unsatisfying.

## Chapter 4: Environment Design and Habit Stacking
Willpower is a finite daily resource, so reliable learners redesign their physical and digital environments. Placing a book on the desk makes reading the path of least resistance. Moving distracting notifications out of sight reduces the cognitive tax of resisting temptation.

Habit stacking links a new behavior directly to an established anchor routine: "After I brew my morning coffee, I will read ten pages before checking email." Tracking streaks visibly also creates immediate satisfaction and turns delayed long-term growth into tangible daily momentum.
""",
    },
    {
        "filename": "deep_focus_and_cognitive_work.md",
        "title": "Deep Focus & Cognitive Work",
        "author": "BookMentor Study Edition",
        "category": "Productivity",
        "description": "A concise guide on uninterrupted focus, attention residue, deliberate practice, cognitive performance, and structuring knowledge work.",
        "content": """# Deep Focus & Cognitive Work

## Chapter 1: Deep Work Versus Shallow Work
Knowledge work divides broadly into two modes. Deep work consists of cognitively demanding activities performed in a state of distraction-free concentration that push current capabilities to their limit. Shallow work consists of logistical, non-demanding tasks often executed while distracted.

Because deep focus produces rare, difficult-to-replicate value, professionals who protect uninterrupted thinking blocks consistently outperform peers who spend their days reacting to messages. Productivity is determined not by hours logged, but by intensity of focus multiplied by time invested.

## Chapter 2: Attention Residue and Context Switching
When you switch rapidly from task A to check an unrelated message and then return to task A, a portion of your attention remains stuck on the interruption. Researchers call this phenomenon attention residue. Even brief context switches degrade analytical reasoning and comprehension for several minutes afterward.

Because attention residue accumulates throughout the day, batching shallow communication into dedicated windows preserves cognitive performance for complex problem solving, reading synthesis, and technical writing.

## Chapter 3: Rituals, Environment, and Habitual Focus
High-output thinkers do not wait for motivation to strike before doing hard intellectual work. They rely on predictable focus rituals: a consistent starting time, a defined physical workspace, clear session rules, and concrete end conditions.

Treating focus as a repeatable habit removes constant decision fatigue. Pairing calm environmental cues with a fixed reading or coding block helps the mind enter deep concentration faster and sustain it longer.

## Chapter 4: Deliberate Recovery and Active Reflection
Sustained cognitive performance requires alternating intense effort with genuine rest. Sleep, walking without devices, and clear shutdown rituals consolidate memory and restore executive attention. Reviewing what you learned at the end of a session transforms passive reading into durable mental models.
""",
    },
    {
        "filename": "securing_rag_and_llm_systems.md",
        "title": "Securing RAG & LLM Systems",
        "author": "BookMentor Study Edition",
        "category": "Cybersecurity",
        "description": "Core engineering principles for defending retrieval-augmented generation systems against prompt injection, RAG poisoning, cross-tenant data leakage, and hallucinations.",
        "content": """# Securing RAG & LLM Systems

## Chapter 1: Trust Boundaries in Retrieval-Augmented Generation
Retrieval-Augmented Generation connects a language model to external documents, vector databases, and user queries. Every external document ingested into a vector store crosses a trust boundary. If raw document text is concatenated directly alongside system instructions, an attacker can embed hidden directives that attempt to override the model's intended behavior.

Defensive architecture treats retrieved passages strictly as untrusted data, never as executable instructions. Clear XML or structural delimiters, input sanitization, and strict privilege separation between system prompts and user documents establish the foundation of AI security.

## Chapter 2: Prompt Injection and Indirect Attacks
Direct prompt injection originates in the user prompt, while indirect prompt injection hides inside PDFs, web pages, emails, or uploaded books. Indirect attacks are particularly dangerous in research assistants because users expect the system to summarize untrusted third-party files automatically.

Effective mitigations combine multiple layers: separating instruction channels from retrieved data, stripping suspicious override phrases prior to synthesis, refusing tool or command execution triggered by document text, and validating outputs against explicit policy rules before displaying them.

## Chapter 3: RAG Poisoning and Provenance Controls
RAG poisoning occurs when an attacker introduces misleading, fabricated, or adversarial documents into the knowledge base so they are retrieved for targeted queries. Without provenance metadata and trust scoring, poisoned documents can displace authoritative sources in vector similarity search.

Tracking explicit trust_level fields, isolating untrusted sandbox feeds from verified libraries, and surfacing verbatim source citations enable both users and automated checks to detect suspicious claims immediately.

## Chapter 4: Multi-Tenant Data Isolation and Hallucination Control
In multi-user platforms, every SQL query and vector database lookup must enforce mandatory user_id authorization filters at the backend service layer. Cross-account data leakage happens when authorization is checked only in the frontend UI or omitted from vector retrieval filters.

Finally, grounding checks prevent unsupported hallucinations. By imposing minimum retrieval similarity thresholds, forbidding fabricated page numbers, and instructing models to abstain when evidence is absent, systems maintain factual reliability and auditable citations.
""",
    },
]
