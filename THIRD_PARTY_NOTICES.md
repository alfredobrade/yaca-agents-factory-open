# Third-party notices

The Docker image includes software made by others, each under its own license. Yacatek is not affiliated with or endorsed by them.

## Hermes Agent
The agent itself. https://github.com/NousResearch/hermes-agent, installed from https://pypi.org/project/hermes-agent/ without changes.

> MIT License
>
> Copyright (c) 2025 Nous Research
>
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

Nous Research also asks redistributions not to reuse its Google OAuth client. This image does not offer signing in with Google.

## Everything else
- **Debian packages:** the license of each one is in `/usr/share/doc/<package>/copyright` inside the image. Source: https://sources.debian.org
- **Python** (PSF License): `/usr/local/lib/python3.12/LICENSE.txt` inside the image.
- **Python packages:** the license of each one is in its `*.dist-info` folder (as a file or in `METADATA`), in `/usr/local/lib/python3.12/site-packages`.

## Services
The agent uses Telegram and the AI service the person chooses (DeepSeek, OpenAI, Alibaba Cloud or Anthropic) with accounts created by the person who installs it, under the terms of each service.
