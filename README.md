# Yaca Agents Factory

[Español](README.es.md) | [Português](README.pt.md)

Your own agent on Telegram, running on your computer. It talks, remembers what you tell it and reminds you of things on time. You answer a few questions and it is ready.

Step-by-step guide: https://yacatek.com/my-agent

## What you need
- [Docker](https://docs.docker.com/get-started/get-docker/) on a computer that stays on: Windows, Mac or Linux.
- A Telegram account.
- An account with an AI service and its key, with some balance: [DeepSeek](https://platform.deepseek.com), [OpenAI](https://platform.openai.com), [Qwen](https://www.alibabacloud.com/help/en/model-studio/) (Alibaba Cloud) or [Claude](https://platform.claude.com). You pay the service directly, by use. The guide shows where to get each key.

## Install
Set it up. It asks for a language (English, Spanish or Portuguese), the AI service and how you want your agent to be:

    docker run --rm -it -v yaca-agent:/data ghcr.io/alfredobrade/yaca-agent setup

Start it:

    docker run -d --name yaca-agent --restart unless-stopped --memory 1g --pids-limit 256 --cap-drop ALL --security-opt no-new-privileges -v yaca-agent:/data ghcr.io/alfredobrade/yaca-agent

Then write to your bot.

## Everyday use
| | |
|---|---|
| Change something | Run the setup again, then `docker restart yaca-agent` |
| See what it is doing | `docker logs yaca-agent` |
| Turn it off or on | `docker stop yaca-agent`, `docker start yaca-agent` |
| Update | `docker pull ghcr.io/alfredobrade/yaca-agent`, `docker rm -f yaca-agent`, and start it again |
| Delete it with its memory | `docker rm -f yaca-agent`, then `docker volume rm yaca-agent`. There is no way back |

## Privacy and limits
- Memory, conversations and keys stay in a Docker volume on your computer. What you write goes through Telegram, and the AI service you chose receives it to answer you.
- It only answers you. It has no access to your files and cannot run programs, browse or listen to audio, not even from a reminder.
- Whoever can use Docker on that computer can read the volume, keys included.
- It is an AI: it can be wrong. Do not trust it alone with something critical, such as medication.

## Make your own template
A template is a folder with the questions (`template.yaml`) and the files the agent starts with (`data/all` for every language, `data/en`, `data/es`, `data/pt`). [`templates/personal`](templates/personal) is the example, and it takes shared questions from [`templates/_common`](templates/_common).

    docker build -t yaca-agent:dev .
    docker run --rm -v ./my-template:/template:ro -e YACA_TEMPLATE=/template yaca-agent:dev check

- `{{id}}` in a `.tmpl` file writes the answer to that question; `{{id:label}}` and `{{id:value}}`, its label or value. A line whose answers are all empty is left out.
- Keys (`type: secret`) cannot be used in files: `check` rejects it.
- `files: { path: { mode: once } }` marks a file that is written only the first time.

Tests: the commands are in [`.github/workflows/test.yml`](.github/workflows/test.yml). They use fake versions of Telegram and the AI service, with no internet.

### Adding an AI service
An option in [`templates/_common/model.yaml`](templates/_common/model.yaml) is enough: `value`, `label`, `model`, `base_url` and `key_url`. Any service with an OpenAI-compatible API works. The setup checks the key and that the model exists in the account.

## License
[MIT](LICENSE). It runs on [Hermes Agent](https://github.com/NousResearch/hermes-agent), by Nous Research; that and the rest of what the image includes is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Yacatek is not affiliated with Nous Research, Telegram or any of the AI services.
