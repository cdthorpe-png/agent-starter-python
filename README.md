<a href="https://livekit.io/">
  <img src="./.github/assets/livekit-mark.png" alt="LiveKit logo" width="100" height="100">
</a>

# LiveKit Agents starter for Python

A starter project for building voice AI apps with [LiveKit Agents for Python](https://github.com/livekit/agents) and [LiveKit Cloud](https://cloud.livekit.io/).

## Getting started

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), which manages Python and the project's dependencies.

1. Install the [LiveKit CLI](https://docs.livekit.io/intro/basics/cli/) and sign in to LiveKit Cloud:

   - **macOS:** `brew install livekit-cli`
   - **Linux:** `curl -sSL https://get.livekit.io/cli | bash`
   - **Windows:** `winget install LiveKit.LiveKitCLI`

   Sign up for a free [LiveKit Cloud](https://cloud.livekit.io/) account if you don't have one, then link it to the CLI:

   ```console
   lk cloud auth
   ```

1. Create your project from this starter:

   ```console
   lk agent init my-agent --template agent-starter-python
   ```

1. Talk to your agent. Run it in your terminal and speak into your microphone:

   ```console
   cd my-agent
   lk agent console
   ```

   If you didn't let `lk agent init` install dependencies, run `uv sync` first.

## Browser control

This project includes Playwright-powered tools that let Jarvis control a real browser. After installing Python dependencies, install the Chromium browser once:

```console
uv run playwright install chromium
```

Optional browser settings can be added to `.env.local` (see `.env.example`): `BROWSER_TYPE`, `BROWSER_HEADLESS`, `BROWSER_SLOW_MO_MS`, `BROWSER_TIMEOUT_MS`, `BROWSER_USER_DATA_DIR`, `BROWSER_ARTIFACTS_DIR`, and `BROWSER_ALLOWED_URL_SCHEMES`.

The browser opens lazily when a browser tool is used. Artifacts such as screenshots, PDFs, and downloads are saved under `browser_artifacts/` by default. For safety, the agent is instructed to ask before destructive actions like purchases, deletions, sending messages, or public posts.

Browser, network, and TV controls are loaded only in their specialist agents, keeping those tools off the default assistant's prompt.

## Windows network connections

Jarvis can inspect the Windows network state through a network specialist. It can show active, established, listening, and UDP connections; identify applications by PID; summarize connection counts; provide a live snapshot; generate a report under `network_reports/`; and open Windows Resource Monitor.

Run the standalone menu with:

```console
uv run python scripts/network_connections.py
```

The voice assistant routes network requests to the specialist automatically.

## Jarvis network widget

Open the desktop network widget with:

```console
uv run python scripts/network_widget.py
```

The widget refreshes network counts every five seconds, shows established and listening connections, generates reports, and opens Windows Resource Monitor.

## Samsung TV control

Jarvis can control a Samsung Tizen TV over your local network: power, volume, channels, inputs, apps, menu navigation, playback, text entry, and the TV browser. This requires the agent to run on the same network as the TV (`lk agent dev`, `lk agent console`, or `uv run src/agent.py start`). A deployment on LiveKit Cloud cannot reach a home LAN TV.

Add these to `.env.local` (see `.env.example`):

```console
SAMSUNG_TV_HOST=192.168.1.62
SAMSUNG_TV_PORT=8002
SAMSUNG_TV_MAC=00:7D:3B:F5:92:78
SAMSUNG_TV_TOKEN_FILE=.secrets/samsung-tv-token.txt
SAMSUNG_TV_TIMEOUT=10
```

`SAMSUNG_TV_HOST` is the TV's IP and `SAMSUNG_TV_MAC` is its Wi-Fi MAC. Find both in the TV's network settings or your router's DHCP client list, and give the TV a DHCP reservation so the IP doesn't change.

Pair once:

```console
uv run python scripts/tv_pair.py
```

The TV shows a permission prompt; choose **Allow** with its remote. The token is saved under `.secrets/` (gitignored) and reused after that.

To turn the TV on from standby, enable **Settings → Connection → Network → Expert Settings → Power On with Mobile** (the label varies by model) so Wake-on-LAN works. Wake-on-LAN over Wi-Fi is model-dependent; powering off and controlling a TV that is already on always works.

The agent exposes `tv_status`, `tv_power`, `tv_volume`, `tv_channel`, `tv_navigate`, `tv_playback`, `tv_launch_app`, `tv_list_apps`, `tv_type_text`, `tv_input`, `tv_key`, and `tv_open_browser`. App names resolve against a built-in map of common apps, then against the TV's installed app list when the TV returns one. Some newer TVs don't return that list, so `tv_list_apps` falls back to the built-in names.

Simulations never touch the real TV: a scenario with `simulate_tv: true` in its `userdata`, or `SAMSUNG_TV_SIMULATE=1` in the environment, makes the TV tools return canned results.

Limitations: volume and channels are step-based, current-app data is limited, and the Samsung local API is unofficial and can change with firmware.

## What's included

The starter includes:

- A simple [voice AI assistant](https://docs.livekit.io/agents/start/voice-ai/) to extend and customize.
- A speech-to-speech assistant using Gemini 3.8 Live through [LiveKit Inference](https://docs.livekit.io/agents/models/realtime/gemini/). It uses LiveKit Cloud credentials instead of a separate Google API key; usage is billed through LiveKit.
  - More than 50 other models are available from OpenAI, Cartesia, Deepgram, and other providers.
  - [Realtime models](https://docs.livekit.io/agents/models/realtime/) such as OpenAI GPT-Live. Many other models are available through the [plugin ecosystem](https://docs.livekit.io/agents/models/#plugins).
- [Expressive mode](https://docs.livekit.io/agents/models/tts/expressive/), on by default, so your agent's voice carries emotion and pacing that fit the conversation.
- [Keyterms](https://docs.livekit.io/agents/models/stt/keyterms/), on by default, so speech recognition gets your names, brands, and jargon right, including names it picks up during the conversation, like a caller's.
- [LiveKit Turn Detector](https://docs.livekit.io/agents/logic/turns/turn-detector/), which knows when the user has finished speaking, in 14 languages.
- [Adaptive interruption handling](https://docs.livekit.io/agents/logic/turns/adaptive-interruption-handling/), which tells a real interruption from an "uh-huh" or background noise, so your agent doesn't stop talking when it shouldn't.
- [Background voice cancellation](https://docs.livekit.io/transport/media/noise-cancellation/).
- Session transcripts, traces, and recordings from LiveKit [Agent Observability](https://docs.livekit.io/testing/observability/).
- [Simulations](https://docs.livekit.io/testing/simulations/) that test full conversations with your agent, run in CI on every merge to `main`.
- A `Dockerfile` for [deploying to LiveKit Cloud](https://docs.livekit.io/deploy/agents/).
- Playwright browser-control tools so the agent can open pages, click, fill forms, extract content, take screenshots, and manage browser state by voice.

The starter works with any [custom web or mobile frontend](https://docs.livekit.io/frontends/) or with [telephony](https://docs.livekit.io/telephony/).

## Run the agent

The `lk agent console`, `lk agent dev`, and `lk agent debugger` commands run your agent on your own machine. To talk to it in your terminal:

```console
lk agent console
```

To connect it to LiveKit Cloud so a frontend, a phone call, or the [Agent Console](https://docs.livekit.io/testing/agent-console/) can reach it:

```console
lk agent dev
```

To let a coding agent or a script test it one text turn at a time, use the [agent debugger](https://docs.livekit.io/testing/debugger/). Each turn prints the agent's reply along with the tool calls and handoffs behind it:

```console
lk agent debugger start
lk agent debugger say "Hi, what can you do?"
lk agent debugger stop
```

In production, run the agent directly:

```console
uv run src/agent.py start
```

## Frontends and telephony

Pair the agent with a prebuilt frontend starter, or add telephony:

| Platform | Link | Description |
|----------|----------|-------------|
| **Web** | [`livekit-examples/agent-starter-react`](https://github.com/livekit-examples/agent-starter-react) | Web voice AI assistant with React & Next.js |
| **iOS/macOS** | [`livekit-examples/agent-starter-swift`](https://github.com/livekit-examples/agent-starter-swift) | Native iOS, macOS, and visionOS voice AI assistant |
| **Flutter** | [`livekit-examples/agent-starter-flutter`](https://github.com/livekit-examples/agent-starter-flutter) | Cross-platform voice AI assistant app |
| **React Native** | [`livekit-examples/voice-assistant-react-native`](https://github.com/livekit-examples/voice-assistant-react-native) | Native mobile app with React Native & Expo |
| **Android** | [`livekit-examples/agent-starter-android`](https://github.com/livekit-examples/agent-starter-android) | Native Android app with Kotlin & Jetpack Compose |
| **Web Embed** | [`livekit-examples/agent-starter-embed`](https://github.com/livekit-examples/agent-starter-embed) | Voice AI widget for any website |
| **Telephony** | [Documentation](https://docs.livekit.io/telephony/) | Add inbound or outbound calling to your agent |

For more options, see the [frontend guide](https://docs.livekit.io/frontends/).

## Testing and debugging

Simulations run full multi-turn conversations between a simulated user and your agent on LiveKit Cloud, then judge each transcript. The scenarios live in [`scenarios.yaml`](scenarios.yaml). Run them locally with the CLI:

```console
lk agent simulate text --scenarios scenarios.yaml
```

The `Simulations` workflow in [`.github/workflows/simulations.yml`](.github/workflows/simulations.yml) runs the same file on every merge to `main`, and on demand from the Actions tab. It doesn't run on every pull request push because each run uses real inference. See the [simulations guide](https://docs.livekit.io/testing/simulations/) for how to write scenarios and read results.

To check a change turn by turn without a live session, use the [agent debugger](https://docs.livekit.io/testing/debugger/) shown in [Run the agent](#run-the-agent).

To debug a running agent, open it in the [Agent Console](https://docs.livekit.io/testing/agent-console/). It shows events, tool calls, and model timing as you talk to the agent. To stream logs from a deployed agent, run `lk agent logs`.

## Using coding agents

This project works with coding agents like [Claude Code](https://claude.com/product/claude-code), [Cursor](https://www.cursor.com/), and [Codex](https://openai.com/codex/).

**Agent skills.** Install LiveKit's [agent skills](https://docs.livekit.io/reference/developer-tools/agent-skills/), which teach your coding agent to build, debug, test, and deploy LiveKit agents:

```console
lk skills install
```

To get the latest skills, run `lk skills update`.

**`AGENTS.md`.** Teaches your coding agent LiveKit's best practices for workflows, handoffs, and testing, and has it check its changes with the [agent debugger](https://docs.livekit.io/testing/debugger/).

For more, see the [coding agents guide](https://docs.livekit.io/intro/coding-agents/).

## Using this template for your own project

After you create your own project from this template:

- **Commit `uv.lock`.** The template doesn't track it, but your project should, for reproducible builds. If you deploy to LiveKit Cloud, commit `livekit.toml` too.
- **Commit the agent skills** and `skills-lock.json`, if you installed them in the project.
- **Add repository secrets.** Add `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and `LIVEKIT_API_SECRET` as [repository secrets](https://docs.github.com/en/actions/how-tos/writing-workflows/choosing-what-your-workflow-does/using-secrets-in-github-actions) so the simulations can run in CI.

## Deploying to production

To deploy the agent to LiveKit Cloud, see the [deployment guide](https://docs.livekit.io/deploy/agents/).

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.


## Optional HTTP Jarvis client

`src/jarvis_client.py` provides a synchronous `JarvisClient` for an **external** service that supports `POST /command` with JSON `{"command": ...}` and `GET /status`, returning JSON. It sends an optional bearer token, raises HTTP errors before decoding JSON, and uses 30-second and 10-second timeouts respectively. Network and JSON errors propagate to the caller. Because it uses synchronous requests, do not call it directly on the LiveKit agent's async event loop; use a worker thread if needed.

**Compatibility:** this repository runs a LiveKit agent and does not implement these HTTP routes. The client alone does not connect to that agent or integrate Copilot; a separately implemented compatible service is required. Use HTTPS for a remote service, especially when sending a bearer token.

Example (configure `JARVIS_BASE_URL` and, optionally, `JARVIS_API_KEY` in the environment; constructing the client makes no request):

```python
import os
from jarvis_client import JarvisClient

client = JarvisClient(
    base_url=os.environ["JARVIS_BASE_URL"],
    api_key=os.environ.get("JARVIS_API_KEY"),
)
# With a compatible service, explicitly call client.get_status() or
# client.send_command("your command here") when you intend to send a request.
```

For this project, use its `uv` environment so the `src` modules and dependencies are available. Do not commit API keys.
