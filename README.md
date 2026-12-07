<div align="center">

<img width="489" height="162" alt="image" src="https://github.com/user-attachments/assets/8a61c5a0-d1e6-4de5-a261-6897c18c2830" />



# Topic2Manim

</div>

Automatic educational video generator using AI and Manim. Converts any topic into a professional animated video with narration and mathematical visualizations.

<div align="center">
  
## User Interface

![video](./public/output6.gif)

</div>

<div align="center">
  
## Examples

</div>

> propmt: How do machines learn to recognize MNIST dataset numbers?
> 
> model: claude-sonnet-4-5-20250929
> 
> response:

<div align="center">

![video](./public/output5.gif)

</div>

> propmt: What is a Markov chain and how are they related to LLMs?
> 
> model: claude-sonnet-4-5-20250929
> 
> response:

<div align="center">

![video](./public/output4.gif)

</div>

> propmt: How does Cramer's rule work for system of linear equations?
> 
> model: claude-sonnet-4-5-20250929
> 
> response:

<div align="center">

![video](./public/output3.gif)

</div>

> propmt: how chat gpt works?
> 
> model: gpt-5.2
> 
> response:

<div align="center">

![video](./public/output.gif)

</div>

> propmt: how tokenization works in chat gpt?
> 
> model: gpt-5.2
> 
> response:

<div align="center">

![video](./public/output2.gif)

</div>

## Features

- **Multi-LLM Support** with automatic fallback: Claude (Anthropic), OpenAI, Google Gemini, Groq, OpenRouter, DeepSeek, Mistral and xAI (Grok)
- **Automatic script generation** using advanced language models
- **Educational animations** with Manim Community Edition
- **Multi-language support** (automatically detects topic language)
- **Optimized videos** of ~60 seconds with multiple scenes
- **Automatic concatenation** of fragments into final video

## Architecture

### System Overview

Topic2Manim is a multi-agent system that orchestrates several specialized components to transform a topic into an educational video. The system follows a pipeline architecture where each agent has a specific responsibility.

```mermaid
graph TB
    subgraph Input
        A[User Topic]
    end
    
    subgraph "LLM Configuration"
        B[setup_llm_client]
        B1[Claude API]
        B2[OpenAI API]
        B3[Gemini / Groq / OpenRouter / DeepSeek / Mistral / xAI]
        B -->|Priority 1| B1
        B -->|Priority 2| B2
        B -->|Priority 3+| B3
    end
    
    subgraph "Agent 1: Script Generation"
        C[animations.py]
        C1[generate_script_json]
        C --> C1
    end
    
    subgraph "Agent 2: TTS Generation"
        D[tts_generator.py]
        D1[generate_complete_audio]
        D2[generate_audio_fragment]
        D3[concatenate_audio_fragments]
        D1 --> D2
        D2 --> D3
    end
    
    subgraph "Agent 3: Manim Code Generation"
        E[manim_generator.py]
        E1[generate_manim_code]
        E --> E1
    end
    
    subgraph "Agent 4: Video Compilation"
        F[concat_video.py]
        F1[compile_video]
        F2[concatenate_videos]
        F3[merge_video_and_audio]
        F1 --> F2
        F2 --> F3
    end
    
    subgraph Output
        G[Final Video with Audio]
    end
    
    A --> B
    B --> C1
    C1 -->|video-output.json| D1
    C1 -->|video-output.json| E1
    D1 -->|audio durations| E1
    E1 -->|.py files| F1
    F1 -->|.mp4 fragments| F2
    D3 -->|audio.mp3| F3
    F2 -->|output_silent.mp4| F3
    F3 --> G
    
    style A fill:#e1f5ff
    style G fill:#c8e6c9
    style C fill:#fff9c4
    style D fill:#ffe0b2
    style E fill:#f8bbd0
    style F fill:#d1c4e9
```

## Installation

First, install uv (if you haven't already):

```bash
# On macOS and Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Or using pip
pip install uv
```

### Setup

```bash
git clone https://github.com/mateolafalce/topic2manim.git
cd topic2manim

# Create virtual environment and install all dependencies
uv sync

# Activate the virtual environment
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

cp .env.example .env
```

## Usage

Start the Flask server:

```bash
python src/main.py
```

Then open your browser and navigate to:
```
http://localhost:5000
```

or 

```bash
docker compose up
```

### Configure API Keys

Add at least one LLM key — any of `CLAUDE_API_KEY`, `OPENAI_API_KEY`,
`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`,
`MISTRAL_API_KEY` or `XAI_API_KEY` — either:

- by editing the `.env` file directly, or
- from the web UI — click **API Keys** in the header and save them there
  (persisted to `.env` and applied without a restart).

Each provider also accepts an optional `<PROVIDER>_MODEL` override; when
unset, a sensible default is used (see `.env.example`). In **Auto** mode the
first configured key in this priority order is used:

`Claude → OpenAI → Gemini → Groq → OpenRouter → DeepSeek → Mistral → xAI`

Groq, OpenRouter, DeepSeek, Mistral and xAI are OpenAI-compatible endpoints,
so they all run through the same client with a per-provider `base_url`.
Google Gemini runs through its REST API (`generativelanguage.googleapis.com`).

> **TTS narration** uses OpenAI's speech API, so it requires an
> `OPENAI_API_KEY` regardless of the LLM provider chosen. Without it, videos
> are generated silently (all other providers work normally).

### Demo Mode (offline)

Sandboxed environments (cloud previews, CI) often block outbound connections
to all LLM APIs. For those cases the app ships a **Demo provider** — select
*"Demo (offline · no API key)"* in the provider dropdown. It generates a
templated educational video locally (title card, key points, step-by-step,
diagram, example, summary) with zero network access, so you can exercise the
complete pipeline end-to-end: topic → script → Manim render → concat →
final video. Content is generic and videos are silent; use a real provider
for actual AI-generated lessons.

### Sandbox / Preview Deployment Notes

This repository has been ported to run in a minimal sandboxed environment
(Debian bookworm) where **apt is unreachable** and only GitHub, npm and PyPI
are accessible. What was ported:

- **`requirements.txt`** added (the Dockerfile referenced it but it was missing).
- **ffmpeg / ffprobe** installed as static binaries via the npm packages
  `@ffmpeg-installer/linux-x64` / `@ffprobe-installer/linux-x64` (symlinked to
  `/usr/local/bin`).
- **cairo / pango graphics stack** (libffi, pcre2, expat, glib, fribidi,
  harfbuzz, pixman, cairo, pango, fontconfig, freetype, pkgconf) built from
  source using public GitHub mirrors, since `pycairo` and `manimpango` publish
  no Linux wheels. See `build-graphics-stack.sh` — it is fully reproducible.
- **Python 3.11 headers** installed from the CPython v3.11.2 source (needed to
  compile `pycairo`); no shared `libpython` is required on Linux.
- **No LaTeX** in the sandbox → the Manim generation prompts now instruct the
  LLM to render math with unicode symbols via `Text()` instead of `Tex()` /
  `MathTex()` (rule also added to the code-fixing REPL prompt).
- **`/api/config` endpoints** (GET/POST) + an "API Keys" settings modal in the
  UI so keys can be configured from the browser without shell access. Keys are
  stored in `.env` and applied to the running server immediately.
- `setup.sh` reproduces the whole environment from a fresh sandbox:
  `./setup.sh && .venv/bin/python src/main.py`


