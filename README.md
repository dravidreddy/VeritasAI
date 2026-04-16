# Veritas AI 🎙️

<div align="center">
  <img src="https://img.shields.io/badge/Status-Production%20Ready-success?style=for-the-badge" alt="Production Ready" />
  <img src="https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Next.js-14-black?style=for-the-badge&logo=next.js" alt="Next.js" />
  <img src="https://img.shields.io/badge/RabbitMQ-FF6600?style=for-the-badge&logo=rabbitmq" alt="RabbitMQ" />
  <img src="https://img.shields.io/badge/AI_Engine-Groq%20%7C%20Whisper-BlueViolet?style=for-the-badge" alt="AI Stack" />
</div>

<br />

**Veritas AI** is an enterprise-grade, event-driven AI recruitment platform. It completely automates high-volume candidate screening, delivering incredibly natural voice-based HR interviews and rigorous technical assessments (MCQ, scenario-based, and live coding) with real-time AI evaluation and dashboard analytics.

---

## 🏗️ Architecture: Event-Driven & Scalable

Veritas AI utilizes a modern, distributed architecture to handle concurrent audio streams and LLM evaluations without bottlenecking the main thread.

### The Pipeline Flow
1. **Magic Link Creation**: Admins generate stateless JWT magic links for specific roles and experience tiers.
2. **Interview Attempt**: Candidates start a session mapping to our `QuestionBank` (700+ curated assessments).
3. **Real-time Streaming**: Voice audio is captured via the browser, streamed using **WebSockets**, and securely finalized into **S3 storage**.
4. **Asynchronous Processing Workers**:
   - Event `interview.audio_uploaded` fires via **RabbitMQ**.
   - **Transcription Worker**: Consumes the event and translates speech using OpenAI's localized **Whisper** engine.
   - **Evaluation Worker**: Processes the transcript utilizing ultra-low latency **Groq (Llama 3)** scoring with **Sentence Transformers** for semantic accuracy pre-filtering.
5. **Atomic Consolidation**: Results are pushed atomically back into **MongoDB**, maintaining integrity across distributed queues.

---

## 🚀 Key Features

* **Voice-First Intelligent Agent**: A conversational flow with seamless turn-taking.
* **Unified Question Bank**: Manages complex testing formats (HR, Code, Voice) organically grouped by role.
* **Role-Based Admin Dashboards**: AI-scored candidate leaderboards featuring deeply analytical feedback and semantic relevance tracking.
* **Stateless Authentications**: JWT magic-link mechanisms prevent link scraping and database bloat.
* **Multi-Tenancy Isolation**: Strong database separation for differing companies and departments.

---

## 🛠️ Technology Stack

**Backend (The Intelligence Engine)**
- **FastAPI / Python**: High-performance asynchronous API layer.
- **MongoDB + Beanie ODM**: Schema-enforced NoSQL persistence.
- **RabbitMQ (aio-pika)**: Fault-tolerant message broker supporting Dead Letter Queues (DLQ).
- **Pydantic V2**: Strict request handling.

**AI Compute Layer**
- **Whisper**: Industry-leading Speech-to-Text inference.
- **Groq LLM**: Supplying blistering fast evaluations and qualitative metrics.
- **Sentence Transformers**: Edge-case vectoring for exact answer matching. 

**Frontend (Client/Candidate Facing)**
- **Next.js 14**: Leveraging Server Components and the App Router.
- **TailwindCSS**: Glassmorphic interfaces with high accessibility standards.

---

## 🚦 Getting Started

### 1. Launch the Stack
You can easily spin up the API, databases, and Message Brokers dynamically:
```bash
docker-compose up --build
```

### 2. Environment Variables (`backend/.env`)
Create a `.env` in the `backend/` directory referencing these required keys:
```ini
MONGODB_URI=mongodb://your-mongo-uri
MONGODB_DATABASE=ai_interview_system
RABBITMQ_URL=amqp://guest:guest@rabbitmq:5672/
REDIS_URL=redis://redis:6379/0

SECRET_KEY=your-secure-jwt-signing-secret
FRONTEND_URL=http://localhost:3000

# Compute Endpoints
GROQ_API_KEY=gsk_your_key
WHISPER_MODEL=base
```

### 3. V2 Question Bank Ingestion
To populate the database with your assessment configurations:
```bash
cd backend
python -m scripts.ingest_questions
```

Explore the documentation visually at `http://localhost:8000/docs` to generate magic links and view endpoints.

---

## 🔭 Future Improvements & Roadmap

Veritas AI is continuously evolving. The following major architectural improvements are currently scheduled on our roadmap:

1. **Context-Aware Bidirectional Cross-Questioning ("On Call" Core Update)**
   - Integrating a seamless, optional resume upload pipeline in the pre-interview flow.
   - Passing ingested resume contexts directly into the AI interviewer logic so it can deviate from static scripts and ask deeply personalized, probing follow-up questions tailored uniquely to the candidate's history.
   
2. **Holistic Multi-Stage Evaluation Aggregation**
   - Updating the analytics worker to pull transcripts from *every component* of the interview (HR responses, coding blocks, evaluation discussions) into a single aggregated scoring cycle. 
   - This ensures the Groq Evaluation LLM has perfect, 360-degree context of candidate performance, completely eliminating disjointed grading or false "skipped question" penalties across separated interview rounds.

---

## 📝 License
Proprietary — Veritas AI
