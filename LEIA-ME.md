# Corte. — seu editor de vídeo

O Corte. roda no seu PC. O vídeo não sai da sua máquina. O Claude recebe só a transcrição e uma folha pequena com quadros do vídeo.

## Instalar

**Jeito normal, com o instalador:** abra o `Corte-Instalador-x.y.z.exe`.

- Ele não pede administrador e não precisa de Python.
- Ele cria o atalho **Corte.** com ícone, no Menu Iniciar e na área de trabalho.
- O Corte. abre numa janela própria, sem navegador e sem tela preta.

**Sem instalador, para testar:**

1. Instale o Python 3.10 ou mais novo em python.org e marque "Add python.exe to PATH".
2. Dê dois cliques em `iniciar.bat`.

Na primeira transcrição, o Corte. baixa o modelo de fala, que tem uns 500 MB.

## Como o instalador é feito (GitHub)

1. Crie um repositório no GitHub e envie esta pasta inteira para ele, incluindo a pasta `.github`.
2. Crie uma tag de versão. Por exemplo: `git tag v1.1.0` e depois `git push --tags`.
3. O GitHub monta sozinho o `Corte-Instalador-1.1.0.exe` e o `Corte-atualizacao-1.1.0.zip` e publica os dois em **Releases**.

Para montar no seu PC, sem o GitHub:

1. Instale o Inno Setup 6.
2. Rode `instalador\montar_runtime.ps1`.
3. Rode `ISCC instalador\corte.iss`.

## Atualização automática

O Corte. procura uma versão nova na Release do GitHub uma vez por dia. Quando acha, aparece o aviso **"Versão x disponível · Atualizar"**. Ao atualizar:

- Ele baixa o pacote, troca só a pasta do programa e oferece **Reabrir agora**.
- Os projetos, modelos e configurações ficam na pasta `dados` e não mudam.

O repositório fica em **Configurações → Atualizações**, e o instalador do GitHub já vem com ele preenchido. A busca não usa senha, então o repositório precisa ser **público**. O código não tem nenhuma chave nem dado seu.

## Conectar o Claude

Em **Configurações**, escolha um modo:

- **Claude Code** (recomendado): usa a sua assinatura, com o login já feito no Claude Code. Não precisa de chave.
- **Chave da API**: é cobrado por uso.
- **Manual**: você copia o pedido e cola numa conversa no claude.ai. Esse modo gasta 0 tokens da sua janela de uso pelo app.

## Economia de tokens

- **Revisão de falas**: os "né", "tipo", as hesitações e as frases repetidas são achados no PC, com 0 tokens. Nada sai sem você escolher Remover ou Manter.
- **Uma chamada por vídeo**: a mesma resposta traz as 3 versões (Direta, História e Curta), a sugestão de gancho, o texto do post e uma sugestão de regra.
- **Ajustes no PC**: trocar de versão, ligar o gancho, mexer em títulos, legendas, cor, cortes, formatos e exportação é feito no PC, com 0 tokens.
- **Ajustes pelo Claude**: ele recebe só a fala resumida e o plano. A estimativa aparece antes de você enviar.
- **Medidor em %**, igual o Claude mostra. Ele acompanha a mesma janela de 5 horas e a mesma semana da sua conta:
  - acha sozinho a hora em que a janela começou, lendo o histórico do Claude Code deste PC;
  - **Acertar com a sua conta** (Configurações): copie de claude.ai → Configurações → Uso a % usada e a hora de reinício, para contar o que você gastou no chat;
  - se o Claude avisar que o limite acabou, o Corte. lê a hora de liberar e põe o vídeo na **fila**;
  - você escolhe em que % o Corte. para (padrão: 90% da janela e 85% da semana).
- **Modelos** (como "Bloqueio sem dó") fazem o Claude responder mais curto.

## Modelos a partir de um vídeo de referência

Em **Modelos → Criar a partir de um vídeo de referência**:

1. O Corte. mede no PC os cortes, o ritmo, o volume e a fala.
2. Uma chamada curta ao Claude olha os quadros e descreve o estilo.
3. O modelo guarda só o estilo. O vídeo de referência é apagado depois da análise.

## Exportar

O botão **Exportar** gera:

- os formatos 9:16, 1:1 e 16:9. No 1:1 e no 16:9, o vídeo vertical fica no centro, com o fundo desfocado, e nenhum título é cortado;
- a legenda `.srt`;
- a capa `.jpg`;
- o texto do post `.txt`.

Os arquivos ficam em `dados\projetos\<projeto>\exportados`.

## Google Drive

Com o **Google Drive para computador** instalado, o Corte. acha a pasta Meu Drive sozinho:

- **Exportar → Salvar também no Google Drive**: os vídeos, a capa e o texto do post vão para `Meu Drive\Corte\<projeto>`.
- **Cópia de segurança**: quando você fecha o Corte. e a cada exportação, a edição dos projetos é copiada para `Meu Drive\Corte\Cópias dos projetos`. Se quiser, os vídeos originais também vão.
- **PC novo**: instale o Corte. e vá em Configurações → **Restaurar do Drive**.

## Onde fica cada coisa

- `app\` é o programa, e as atualizações trocam esta pasta.
- `runtime\` é o Python próprio do Corte.
- `dados\` guarda seus projetos, a biblioteca, os modelos, as configurações e o registro de uso (`uso.jsonl`). Se algo der errado, veja o `corte.log` nessa pasta.
