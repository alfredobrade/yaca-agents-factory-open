# Yaca Agents Factory

[English](README.md) | [Español](README.es.md)

Seu próprio agente no Telegram, rodando no seu computador. Ele conversa, lembra o que você conta e avisa na hora certa. Você responde algumas perguntas e ele fica pronto.

Guia passo a passo: https://yacatek.com/pt/my-agent

## O que você precisa
- [Docker](https://docs.docker.com/get-started/get-docker/) em um computador que fique ligado: Windows, Mac ou Linux.
- Uma conta no Telegram.
- Uma conta em um serviço de IA e sua chave, com algum saldo: [DeepSeek](https://platform.deepseek.com), [OpenAI](https://platform.openai.com), [Qwen](https://www.alibabacloud.com/help/en/model-studio/) (Alibaba Cloud) ou [Claude](https://platform.claude.com). Você paga direto ao serviço, por uso. O guia mostra onde conseguir cada chave.

## Instalar
Configure. Ele pergunta o idioma (português, inglês ou espanhol), o serviço de IA e como você quer que seu agente seja:

    docker run --rm -it -v yaca-agent:/data ghcr.io/alfredobrade/yaca-agent setup

Ligue:

    docker run -d --name yaca-agent --restart unless-stopped --memory 1g --pids-limit 256 --cap-drop ALL --security-opt no-new-privileges -v yaca-agent:/data ghcr.io/alfredobrade/yaca-agent

Depois escreva para o seu bot.

## No dia a dia
| | |
|---|---|
| Mudar algo | Rode o setup de novo e depois `docker restart yaca-agent` |
| Ver o que ele está fazendo | `docker logs yaca-agent` |
| Desligar ou ligar | `docker stop yaca-agent`, `docker start yaca-agent` |
| Atualizar | `docker pull ghcr.io/alfredobrade/yaca-agent`, `docker rm -f yaca-agent`, e ligue de novo |
| Apagar com a memória | `docker rm -f yaca-agent` e depois `docker volume rm yaca-agent`. Não tem volta |

## Privacidade e limites
- A memória, as conversas e as chaves ficam em um volume do Docker no seu computador. O que você escreve passa pelo Telegram, e o serviço de IA que você escolheu recebe para responder.
- Ele só responde a você. Não acessa seus arquivos e não pode executar programas, navegar nem ouvir áudios, nem a partir de um lembrete.
- Quem puder usar o Docker nesse computador pode ler o volume, inclusive as chaves.
- É uma IA: pode errar. Não confie só nela para algo crítico, como um remédio.

## Fazer seu próprio modelo, testes
Está no [README em inglês](README.md#make-your-own-template).

## Licença
[MIT](LICENSE). Funciona com o [Hermes Agent](https://github.com/NousResearch/hermes-agent), da Nous Research; isso e o resto do que a imagem inclui está em [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). A Yacatek não é afiliada à Nous Research, ao Telegram nem a nenhum dos serviços de IA.
