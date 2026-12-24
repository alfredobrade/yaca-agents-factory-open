# Yaca Agents Factory

[English](README.md) | [Português](README.pt.md)

Tu propio agente en Telegram, andando en tu computadora. Charla, recuerda lo que le contás y te avisa a tiempo. Respondés unas preguntas y queda listo.

Guía paso a paso: https://yacatek.com/es/my-agent

## Qué necesitás
- [Docker](https://docs.docker.com/get-started/get-docker/) en una computadora que quede prendida: Windows, Mac o Linux.
- Una cuenta de Telegram.
- Una cuenta en un servicio de IA y su clave, con algo de saldo: [DeepSeek](https://platform.deepseek.com), [OpenAI](https://platform.openai.com), [Qwen](https://www.alibabacloud.com/help/en/model-studio/) (Alibaba Cloud) o [Claude](https://platform.claude.com). Le pagás directo al servicio, por uso. La guía muestra dónde sacar cada clave.

## Instalar
Configuralo. Pregunta el idioma (español, inglés o portugués), el servicio de IA y cómo querés que sea tu agente:

    docker run --rm -it -v yaca-agent:/data ghcr.io/alfredobrade/yaca-agent setup

Encendelo:

    docker run -d --name yaca-agent --restart unless-stopped --memory 1g --pids-limit 256 --cap-drop ALL --security-opt no-new-privileges -v yaca-agent:/data ghcr.io/alfredobrade/yaca-agent

Después escribile a tu bot.

## En el día a día
| | |
|---|---|
| Cambiar algo | Volvé a correr el setup y después `docker restart yaca-agent` |
| Ver qué está haciendo | `docker logs yaca-agent` |
| Apagarlo o prenderlo | `docker stop yaca-agent`, `docker start yaca-agent` |
| Actualizar | `docker pull ghcr.io/alfredobrade/yaca-agent`, `docker rm -f yaca-agent`, y encendelo de nuevo |
| Borrarlo con su memoria | `docker rm -f yaca-agent` y después `docker volume rm yaca-agent`. No hay vuelta atrás |

## Privacidad y límites
- La memoria, las charlas y las claves quedan en un volumen de Docker en tu computadora. Lo que escribís pasa por Telegram, y el servicio de IA que elegiste lo recibe para responderte.
- Solo te responde a vos. No accede a tus archivos y no puede ejecutar programas, navegar ni escuchar audios, tampoco desde un recordatorio.
- Quien pueda usar Docker en esa computadora puede leer el volumen, claves incluidas.
- Es una IA: puede equivocarse. No le confíes solo a ella algo crítico, como una medicación.

## Hacer tu propia plantilla, pruebas
Está en el [README en inglés](README.md#make-your-own-template).

## Licencia
[MIT](LICENSE). Funciona con [Hermes Agent](https://github.com/NousResearch/hermes-agent), de Nous Research; eso y lo demás que incluye la imagen está en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Yacatek no está afiliado a Nous Research, Telegram ni a ninguno de los servicios de IA.
