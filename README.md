# IsenControl

**Versão 1.0.0**

<p align="center"><img src="assets/logo-128.png" width="96" alt="IsenControl"></p>

## ATENÇÃO

A instalação e uso são por conta e risco do usuário, especialmente com relação a danos ou prejuízos decorrentes de seu uso.

## HISTÓRIA

Adquiri o Water Cooler SuperFrame Isengard Smart, mas foi frustrante descobrir que o fabricante não oferecia suporte ao Linux e os projetos paralelos que encontrei na internet também não resolveram o problema. Logo, o visor LCD se tornou inútil. Por isso, criei o IsenControl: um aplicativo gratuito e de código aberto que atualiza o visor com a temperatura da CPU e as rotações das ventoinhas e da bomba, além de controlar as cores e os efeitos da iluminação RGB em configurações compatíveis.

## ISENCONTROL

Aplicativo Linux para atualizar CPU, FAN Speed e PUMP Speed no **SuperFrame
Isengard Smart** e controlar a iluminação por USB/HID direto em uma controladora
compatível. Projeto independente, sem vínculo com a fabricante.

![Tela do IsenControl — aba Visor](assets/screenshot.png)

## Recursos

- Interface Qt com ícone próprio, controles escuros e abas de tamanho estável.
- Atualização dos sensores a cada **2 segundos** por padrão, configurável entre 1 e 3600 s.
- Descoberta da conexão do visor e da interface RGB, com seleção manual sempre disponível.
- Tentativa de identificação automática de CPU, FAN e PUMP pelos rótulos do Linux.
- Paleta única com saturação/brilho, matiz e entrada hexadecimal. Os campos principais mostram amostras de cor.
- Efeitos estático, randômico, piscando e por temperatura; brilho do anel entre 0 e 100%.
- Perfil de correção do pump e alternativa RGB direto, com cores vivas e apagadas preservadas.
- Nove faixas térmicas fixas, com cores editáveis e transição suave.
- Inicialização após o login gráfico habilitada por padrão na instalação.
- Fechar pelo **X** mantém as rotinas na bandeja; menu **Abrir / Encerrar**.
- Nove idiomas, escolhidos no instalador e alteráveis imediatamente no app.
- Instalador genérico por usuário; sem depender de RPM, DEB ou systemd.
- Prévia sem transmissão e CLI independente para o visor.

**O app atualiza números e LEDs. Não controla rotação física, PWM, curvas de
ventilação, BIOS, firmware nem imagens do LCD físico.** O controle de bomba e
ventoinhas continua sendo responsabilidade da placa-mãe/controladora existente.

## Compatibilidade

### Sistema

Requisitos:

- Linux, Python **3.11+**, `venv`, `ensurepip` e acesso aos sensores `hwmon`;
- Qt 6 para Python: `PySide6-Essentials>=6.4,<7`;
- pySerial 3.5 para comunicação com o visor;
- sessão gráfica X11 ou Wayland com as bibliotecas requeridas pelo Qt;
- padrões XDG para atalhos/autostart; permissões para tty e hidraw;
- bandeja com **StatusNotifierItem/AppIndicator ou XEmbed** para ocultar a janela.

O instalador não depende do gerenciador de pacotes da distribuição. Isso não
significa compatibilidade garantida com qualquer Linux: Python, bibliotecas Qt,
arquitetura, libc, desktop e suporte do kernel precisam ser compatíveis. Wheels
oficiais Qt atendem combinações específicas; sistemas antigos ou com musl, como
Alpine, podem exigir uma adaptação do empacotamento para o Qt local; o instalador
genérico usa dependências Python isoladas e wheels compatíveis.

O instalador e o aplicativo usam ambientes virtuais separados, sem acesso aos
pacotes Python do sistema ou do usuário. O instalador obtém dependências
compatíveis no PyPI, ou no wheelhouse fornecido, e verifica a consistência com
`pip check`. Isso evita misturar versões de PySide6 e Shiboken da distribuição.
Não instala pacotes do sistema nem executa `sudo` automaticamente.

No GNOME, pode ser necessário habilitar uma extensão de AppIndicator/StatusNotifier.
Se nenhuma bandeja estiver disponível, o **X mantém a janela acessível**, com uma
mensagem explicativa. O aplicativo não cria uma bandeja que o desktop não oferece.
O botão **Encerrar** em Configurações continua disponível.

### Hardware

| Função | Combinação suportada |
| --- | --- |
| Visor numérico | Isengard Smart 360 mm, ponte USB CH340 `1a86:7523`, protocolo descrito abaixo |
| RGB direto | ASUS ProArt X870E-CREATOR WIFI, AURA `0b05:19af`, firmware `AULA3-AR32-0309`, tabela compatível |
| Sensores | Valores exportados pelo kernel em `/sys/class/hwmon` |

O CH340 também existe em outros produtos; o ID sozinho não prova que um aparelho
seja este watercooler. O software valida identidade e ACK, mas a seleção física
correta continua necessária. Não se presume suporte ao Isengard Magic ou a
outras revisões.

O RGB usa o protocolo direto da controladora ASUS, seguindo a lógica da utilidade
independente usada como referência. **Não usa servidor, SDK ou instalação de
OpenRGB.** Outros modelos de placa/controladora são recusados antes de enviar cor.
As constantes de modelo, ID e firmware identificam uma família de hardware,
não uma unidade ou pessoa.

## Instalar

Extraia o ZIP e abra um terminal na pasta `IsenControl`:

```bash
python3 --version
python3 -c 'import venv, ensurepip'
sh install.sh
```

Se faltarem módulos, instale Python 3.11+ e seu suporte a ambientes virtuais pelo
gerenciador da distribuição. Debian/Ubuntu normalmente separam `python3-venv`;
outras distribuições podem incluir `venv` no próprio Python. As dependências
nativas do Qt também precisam estar disponíveis. Consulte o
[guia oficial do Qt para Python](https://doc.qt.io/qtforpython-6/gettingstarted.html).

Execute **como usuário normal, sem sudo**. O script prepara primeiro o ambiente
isolado da janela do instalador, mesmo quando há Qt no sistema. Essa preparação
pode baixar arquivos;
suas mensagens iniciais de dependências são em inglês, salvo `--language` explícito.

Na janela:

1. Escolha o idioma. **Inglês (English)** é o padrão da primeira instalação.
2. **Abrir ao entrar no Linux** vem marcado; desmarque se não desejar autostart.
3. **Abrir ao concluir** também vem marcado.
4. Clique em **Instalar / atualizar**.

![Instalador do IsenControl](assets/installer.png)

Ao concluir com **Abrir ao concluir** marcado, o instalador aguarda a confirmação
de abertura da janela, fecha a primeira tela e libera o terminal. O aplicativo
continua em processo independente, com entrada/saídas separadas do terminal. Se
a abertura falhar, a janela do instalador permanece acessível e informa o erro.

O programa preserva as configurações existentes e adiciona o ícone ao menu.
As opções de idioma e autostart escolhidas no instalador passam a valer na atualização.
A instalação não envia comandos ao visor/RGB; abrir o app inicia as rotinas salvas.

### Instalação pelo terminal

```bash
sh install.sh --cli
sh install.sh --cli --language pt_BR --launch
sh install.sh --cli --no-autostart
```

Idiomas disponíveis:

| Código | Idioma |
| --- | --- |
| `en` | Inglês (English), padrão |
| `pt_BR` | Português — Brasil |
| `pt_PT` | Português — Portugal |
| `de` | Alemão (Deutsch) |
| `es` | Espanhol (Español) |
| `fr` | Francês (Français) |
| `zh_CN` | Chinês simplificado (中文) |
| `ja` | Japonês (日本語) |
| `it` | Italiano |

A fonte incluída contém os caracteres usados nas traduções chinesa e japonesa.
Não é necessário instalar fontes globalmente.

### Instalação offline

O wheel do pySerial está incluído; os wheels Qt, maiores e específicos da
plataforma, **não estão**. Em uma máquina com a mesma arquitetura e um Python
compatível, prepare um diretório de dependências:

```bash
python3 -m pip download -r requirements.txt --dest wheelhouse
```

Transfira também esse diretório e execute:

```bash
sh install.sh --offline --wheelhouse ./wheelhouse
```

O modo offline falha explicitamente se faltar uma dependência compatível; não
faz download silencioso. O Qt instalado pela distribuição não é reutilizado pelo
instalador genérico; inclua os wheels Qt e Shiboken compatíveis no wheelhouse.

### Locais de instalação

| Conteúdo | Caminho padrão |
| --- | --- |
| Código e ambiente virtual | `~/.local/share/isencontrol/app/` |
| Atalho | `~/.local/share/applications/isencontrol.desktop` |
| Ícone | `~/.local/share/icons/hicolor/128x128/apps/isencontrol.png` |
| Configuração | `~/.config/isencontrol/config.json` |
| Autostart | `~/.config/autostart/isencontrol.desktop` |
| Trava da instância, IPC e cache do instalador/pip | `~/.cache/isencontrol/` |
| Trava cooperativa RGB compatível com a utilidade de referência | `/tmp/asus-pump-UID.lock` |

`XDG_DATA_HOME`, `XDG_CONFIG_HOME` e `XDG_CACHE_HOME` absolutos são respeitados.
Não há nome de usuário, número de tty/hidraw ou caminho USB físico individual
fixado no código. A configuração JSON é gravada atomicamente, com permissão `0600`.

### Permissões USB opcionais

Se houver acesso negado em um sistema com udev e sessão compatível com `uaccess`:

```bash
sudo sh permissions.sh
```

O passo é separado da instalação normal. Cria
`/etc/udev/rules.d/70-isencontrol.rules`, recarrega regras e solicita eventos tty/hidraw.
Concede acesso à sessão gráfica ativa para os dois IDs suportados, sem liberar
os dispositivos globalmente com `0666`. Reconecte os dispositivos ou refaça o
login se necessário. Em sistemas sem udev/logind, use o mecanismo da distribuição.
O aplicativo deve continuar sendo executado sem root.

## Configurar visor e sensores

Ao abrir, as rotinas começam usando as últimas opções salvas. Na primeira
execução, o visor está habilitado, o intervalo é 2 s e todos os seletores são
**Automático**. O RGB físico começa **desabilitado** até configurar sua ligação.

### Conexão do visor

Na aba **Visor**, Automático busca um único candidato USB compatível. Se nenhum
ou vários forem encontrados, escolha na lista. Ela é atualizada periodicamente;
**Buscar novamente** faz a busca imediatamente. O app não envia sondagens a todas
as portas para decidir por tentativa.

É possível escolher ou digitar `/dev/ttyUSBN` e aliases `/dev/serial/by-id/` ou
`/dev/serial/by-path/`. A identidade USB continua sendo verificada. Selecione na
lista para aplicar imediatamente; para texto digitado, pressione Enter ou use
**Salvar alterações**. A porta pode ser trocada a qualquer momento. A roda do mouse não troca seleções
nem intervalos; ela pode ser usada para rolar a página. Abra uma lista e clique
para selecionar. A digitação manual de portas e sensores continua disponível.

Automático redescobre a porta após falhas. Um caminho manual precisa continuar
válido ou ser alterado pelo usuário. Os números das interfaces não são presumidos.

### CPU, FAN e PUMP

- CPU inicia em **Automático** e procura `Tctl` em `k10temp` ou `Package id` em
  `coretemp`. O campo não oferece "Não configurado"; uma escolha vazia é
  recuperada como Automático. A seleção manual de um sensor válido continua disponível.
- FAN automático tenta um rótulo explícito de ventoinha da CPU, como `CPU FAN`.
- PUMP automático tenta um rótulo explícito contendo `PUMP`, como `AIO_PUMP`.
- Os rótulos têm prioridade. Sem rótulos, há um perfil específico da ASUS
  ProArt X870E-CREATOR WIFI com driver `nct6799`: CPU_FAN em `fan1_input` e
  AIO_PUMP em `fan7_input`. Ele pressupõe esses conectores físicos e resolve
  novamente o chip, sem fixar `hwmonN`. Se a ligação for diferente, selecione
  os sensores manualmente. Outros modelos não herdam esse mapeamento.
- A escolha automática exige **um único candidato** para cada função.
- Sem rótulos e sem perfil de placa compatível, ou com ambiguidade, use a seleção manual. **Não há estimativa por RPM,
  associação universal fan1/fan2 ou multiplicador para simular a bomba.**
- A seleção manual continua disponível a qualquer momento, inclusive para voltar
  a Automático. **Buscar novamente** atualiza sensores/rótulos; Diagnóstico mostra leituras.

Os seletores `hwmon:DRIVER:CANAL_input` sobrevivem à renumeração `hwmonN`. Se houver
chips repetidos com o mesmo nome, escolha um caminho absoluto de sensor;
esse caminho pode precisar de ajuste após uma reinicialização.

Ausência de leitura aparece como **—**, enquanto uma leitura real de 0 aparece
como **0**. Se apenas um RPM automático estiver disponível, ele aparece na prévia,
mas o pacote físico envia só temperatura até ambos estarem disponíveis. O protocolo
completo exige PUMP e FAN juntos; o app não inventa o campo faltante. O pacote
reduzido preserva os RPM anteriormente mostrados no LCD, que podem ficar antigos.
Se um sensor **manual** configurado falhar, a transmissão é interrompida e sinalizada.

A leitura usa diretamente o `hwmon`; o pacote `lm-sensors` não é uma dependência
obrigatória e não é instalado automaticamente. Ele pode ajudar no diagnóstico,
mas instalar o comando `sensors` não substitui o suporte do kernel ao chip.
O app não carrega drivers, altera PWM ou modifica a BIOS. O kernel precisa expor
os sensores. O nome do conector na placa, sozinho, não garante que o driver forneça
um rótulo correspondente.

## Iluminação direta

![Tela do IsenControl — aba Iluminação](assets/screenshot-rgb.png)

Na aba **Iluminação**, selecione a interface da controladora e a saída ARGB 1, 2 ou 3.
A busca automática usa o ID USB e o nome do controlador; não depende de um número
`hidraw` fixo. Também é possível selecionar/digitar outra interface validada a
qualquer momento. Com várias candidatas, a escolha é manual.

**A saída ARGB não é descoberta eletricamente.** Escolha a que está ligada ao anel.
Um hub que replica o sinal pode mudar também outros LEDs conectados à mesma saída.
O sistema não consegue separar esses componentes apenas por software.

Escolha um efeito e habilite **Controlar os LEDs da bomba**; salve as alterações.
A paleta permite clicar/arrastar, digitar HEX e copiar a cor. Cancelar não aplica.
Selecionar uma cor e confirmar salva a escolha e atualiza um RGB já habilitado.
A imagem acompanha o efeito mesmo quando a saída física está desativada.

A cor única aparece apenas em **Estático** e **Piscando**. Em **Temperatura**,
o botão **Configurar Temperaturas** abre a aba das nove faixas; são essas cores
que comandam os LEDs. Em **Randômico**, as cores são geradas pelo efeito.

A paleta aceita RGB de 24 bits, inclusive cores intermediárias, cinzas e tons
menos saturados. O perfil **Correção para o pump Isengard**, padrão, converte
sRGB para intensidade linear e aplica ganhos fixos de R=1/3, G=1/3 e B=1 ao
anel. Esse equilíbrio aproximado foi comparado visualmente no pump suportado.
Ele reduz a contribuição excessiva de vermelho/verde observada nas misturas.
Não há inversão de bits ou troca dos canais RGB.

**RGB direto** envia os valores escolhidos sem essa correção. Com brilho em 100%,
esse modo preserva cada um dos 256 níveis de cada canal nos bytes de saída,
permitindo todas as combinações de 24 bits que o protocolo consegue transmitir.

**Brilho do anel** multiplica todos os canais pelo mesmo fator entre 0 e 100%.
O brilho contido na própria cor também é respeitado: `#00DBFF` é mais vivo que
`#46919D`. O código não normaliza cada seleção para o canal mais brilhante,
pois isso faria cores apagadas brilharem mais do que deveriam. Escolher 0% apaga
o anel intencionalmente. A mudança desse controle não reconecta o HID nem
reinicializa o modo dos LEDs.

Correção perceptual e redução de brilho precisam ser arredondadas aos 8 bits
por canal do dispositivo; tons muito baixos podem coincidir. Os testes visuais
não certificam uma
correspondência colorimétrica perfeita com todo monitor, revisão de LED ou
iluminação ambiente. Não há perfil obtido por um colorímetro.

Por exemplo, com CPU em 56,2 °C e modo Temperatura, a cor inicial é o laranja da
faixa 50–59,9 °C. Escolher azul no modo Estático não modifica essa faixa; para
colocá-la em azul, altere a cor correspondente na aba Temperaturas.

![Paleta única com HEX](assets/screenshot-palette.png)

| Efeito | Funcionamento |
| --- | --- |
| Estático | Mantém a cor escolhida; mudanças fazem transição |
| Randômico | Escolhe cores saturadas e interpola entre elas |
| Piscando | Alterna a cor e apagado, intencionalmente |
| Temperatura | Usa a cor da faixa térmica fixa correspondente à CPU |

O passo do efeito vai de 0,25 a 60 s. Um ciclo piscando completo dura dois passos.
As transições usam interpolação com correção de gama, aproximadamente 20 quadros/s
e duração de até 1 s, sem inserir quadro apagado. Alterar a temperatura no meio
de uma transição parte da cor intermediária atual. **Piscar** e escolher preto
são as exceções intencionais à iluminação contínua. A fluidez física depende do
controlador, do LED e da cadência disponível no SO.

Firmware e tabela são consultados antes das escritas de inicialização. O backend
envia `EC 52 53 00 01` para streaming ARGB Gen1 e então seleciona Direct no canal
validado, seguindo a inicialização do driver de referência. Isso evita depender
do estado que outro programa deixou na controladora. A sessão permanece aberta;
a troca de cor não reinicializa o modo nem envia um quadro preto. São enviados
blocos de cor uniforme para até 120 LEDs da saída selecionada. Não se presume
endereçamento individual de cada ranhura da bomba.

Se um processo OpenRGB do **mesmo usuário** estiver em execução, a rotina de
coordenação da utilidade de referência o pausa brevemente com `SIGSTOP` durante
a transação e retoma em `finally` com `SIGCONT`, conferindo identidade do processo.
Não exige esse programa, não usa seu SDK e não o encerra. Um processo que já
estava pausado permanece pausado. Um concorrente de outro usuário é recusado.
Outros programas que escrevam no mesmo HID precisam ser fechados manualmente;
escritores contínuos podem sobrescrever as cores após cada envio. Um encerramento
forçado como `SIGKILL` impede a execução de qualquer bloco de limpeza.

### Faixas fixas

![Tela do IsenControl — aba Temperaturas](assets/screenshot-ranges.png)

| Temperatura | Cor inicial |
| --- | --- |
| Até 29,9 °C | Verde |
| 30,0–39,9 °C | Amarelo |
| 40,0–49,9 °C | Âmbar |
| 50,0–59,9 °C | Laranja |
| 60,0–69,9 °C | Laranja intenso |
| 70,0–79,9 °C | Coral |
| 80,0–89,9 °C | Vermelho |
| 90,0–99,9 °C | Vermelho intenso |
| A partir de 100,0 °C | Vermelho escuro |

**Somente as nove cores são editáveis.** A primeira inclui 29,9 e a última inclui
100,0 para não deixar lacunas. A escolha usa a leitura arredondada a um décimo.
Sem temperatura válida, não há cor térmica inventada. As faixas não representam
uma avaliação de segurança térmica de cada CPU.

O pacote numérico continua limitado a **0–99,9 °C e 0–9999 RPM**. Valores fora
desses limites não são truncados ou mascarados: o envio ao LCD é suspenso com erro.
O RGB térmico pode representar temperaturas acima de 100 °C normalmente.

## Bandeja, inicialização e idioma

- O autostart ocorre **depois do login gráfico**, usando XDG, com `--start-hidden`.
- Se houver bandeja, a janela inicia oculta e as rotinas começam imediatamente.
- Clicar no **X** oculta a janela; não para as atualizações.
- Botão direito no ícone ao lado do relógio: **Abrir** mostra a janela e **Encerrar**
  para as rotinas, fecha as conexões e encerra o processo.
- Abrir o app pelo menu novamente restaura a instância existente, inclusive oculta.
- Sem bandeja, a janela permanece visível. Em desktops sem XDG Autostart, configure
  a inicialização no mecanismo próprio do ambiente.
- **Pausar / Retomar** controla as rotinas sem encerrar o aplicativo.
- **Configurações → Idioma** altera imediatamente janela, diálogos e menu da bandeja.

Parar o programa não restaura automaticamente o efeito anterior: visor e LEDs
podem conservar o último valor/cor, inclusive apagado no efeito piscando.
Nenhuma dessas operações muda a velocidade física da bomba ou ventoinhas.

## Prévia e execução pelo código-fonte

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --find-links wheels -r requirements.txt
.venv/bin/python isencontrol_gui.py --preview
```

`--preview` lê sensores e anima a imagem, mas bloqueia saídas de hardware.
Sem essa opção, a abertura inicia as rotinas salvas. Depois da instalação, o
interpretador fica em `~/.local/share/isencontrol/app/.venv/bin/python` por padrão.
A prévia requer Qt, mas não depende de pySerial para transmitir, pois não abre a porta.

## Atualizar e remover

Use **Encerrar** no menu da bandeja antes de atualizar/remover. Baixe o código novo
e rode `sh install.sh` novamente. A trava da instância impede atualizar arquivos
usados por uma GUI aberta.

```bash
sh uninstall.sh                 # mantém a configuração
sh uninstall.sh --remove-config
```

O desinstalador remove o app, ícone, atalho e autostart. O cache de dependências
fica em `~/.cache/isencontrol/` e pode ser apagado manualmente com o app fechado.
A regra udev opcional é global e permanece; remova explicitamente
`/etc/udev/rules.d/70-isencontrol.rules` e recarregue as regras se não a quiser mais.

## CLI e protocolo do visor

O módulo numérico funciona sem Qt. Sua CLI técnica mantém mensagens em português
para compatibilidade; a janela do aplicativo e do instalador têm os nove idiomas.

```bash
python3 isengard_smart.py --list-ports
python3 isengard_smart.py --list-sensors
python3 isengard_smart.py                     # simulação, sem abrir a serial
python3 isengard_smart.py --send --forever --interval 2 \
  --pump-sensor 'hwmon:DRIVER:fanN_input' \
  --fan-sensor 'hwmon:DRIVER:fanM_input'
```

Substitua DRIVER/N/M pelos canais identificados. `config.example.toml` documenta
a configuração independente da CLI. O envio exige `--send`. Não use a CLI com
envio ao mesmo tempo que a GUI acessa a mesma porta.

Conexão **115200 baud, 8N1**, sem controle de fluxo:

| Operação | TX hexadecimal | ACK |
| --- | --- | --- |
| Reativar / keepalive | `02 01 00` | `31` |
| Temperatura | `01 01 TT TT` | `21` |
| Temperatura + PUMP + FAN | `01 01 TT TT PP PP FF FF` | `21` |
| Apagar o visor | `02 00 01` | `30` |

Campos uint16 big-endian. Temperatura em décimos de °C; RPM inteiros. Ordem:
**temperatura, bomba, ventoinha**. `01 01 02 A8` representa 68,0 °C.
A GUI não envia o comando de apagar ao fechar. Aguarda cerca de 1 segundo de
estabilização após abrir a serial, evitando falha no primeiro ACK e ciclos de
reabertura. Mantém a porta aberta, verifica
ACK e renova keepalive periodicamente. Sem ACK, não anuncia atualização confirmada.

## Solução de problemas

| Sintoma | Verificação |
| --- | --- |
| Qt não instala | Python/arquitetura/libc compatíveis, internet ou wheelhouse completo; a instalação genérica exige wheels compatíveis |
| Falha de plugin `xcb`/Wayland | Bibliotecas nativas do Qt ausentes; consulte os pacotes da distribuição e a documentação Qt |
| Nenhuma conexão automática | Cabo USB interno, driver `ch341`, permissões; escolha manual se houver várias candidatas |
| CPU/FAN/PUMP ausentes | Suporte hwmon do kernel, rótulos e seleção manual; um zero verdadeiro é mantido |
| Apenas temperatura muda no LCD | Falta um dos RPM automáticos; selecione ambos os sensores corretos |
| RGB recusado | Interface, placa, firmware e tabela suportados; permissões e saída ARGB escolhida |
| Cor enviada mas anel não muda | Ligação física, hub replicador e outros escritores RGB; envio HID não é confirmação visual |
| Ícone de bandeja ausente | Suporte StatusNotifier/AppIndicator/XEmbed do desktop; habilite-o para ocultar a janela |
| Segunda abertura não restaura | Confira a sessão gráfica e o diretório XDG de cache; encerre a instância anterior antes de reinstalar |
| Ambiente quebrou após atualizar Python | Encerre e reinstale com o novo interpretador compatível |

## Estrutura do projeto

```text
IsenControl/
├── install.sh, install.py, uninstall.sh
├── permissions.sh
├── isencontrol_gui.py          # janela, bandeja e seletores
├── qt_ui.py                   # tema, paleta e prévia do pump
├── isencontrol_core.py         # configuração, validação e efeitos
├── isencontrol_engine.py       # workers independentes
├── rgb_backends.py             # protocolo direto ASUS HID
├── isengard_smart.py           # protocolo numérico e CLI
├── i18n.py, locales/           # nove catálogos offline
├── fonts/                     # subconjunto CJK e licença OFL
├── assets/                    # imagens, logo e capturas ilustrativas
├── wheels/                    # pySerial e licença
├── config.example.toml
├── requirements.txt
├── SHA256SUMS
└── LICENSE
```

O aplicativo foi validado com testes automatizados de sensores, configuração,
protocolo serial, comunicação RGB simulada e interface gráfica. A distribuição
contém os arquivos necessários para instalar e executar o programa.

A validação de hardware incluiu 20 cores em dois níveis de brilho e atualizações
reais de CPU/FAN/PUMP confirmadas pelo ACK do LCD. Isso não equivale a validar
todas as revisões do produto nem a uma calibração por instrumento.

Para verificar os arquivos distribuídos:

```bash
sha256sum -c SHA256SUMS
```

## Privacidade e publicação no GitHub

O código e esta documentação não contêm caminhos pessoais fixos, nomes de usuário,
números de série individuais, logs reais ou mapeamentos USB físicos de uma máquina.
As capturas mostram a interface e leituras de sensores, sem identificadores
individuais do computador. O app não envia telemetria,
não acessa serviços RGB em rede e mantém configuração/diagnóstico localmente.
O instalador pode acessar PyPI para obter dependências; `--offline` impede isso.

Configurações e diagnósticos locais podem conter caminhos e rótulos do computador
que executa o app. Eles não são parte da distribuição. Não publique esses dados;
o `.gitignore` exclui ambientes, configurações comuns, caches e logs.

Dentro da pasta extraída, para iniciar um repositório:

```bash
git init -b main
git add .
git commit -m "Add IsenControl"
```

Crie um repositório vazio no GitHub e configure a URL fornecida por ele como
remoto. O instalador não publica arquivos automaticamente.

## Referências e licenças

- [Ambientes virtuais Python](https://docs.python.org/3/library/venv.html).
- [Verificação de dependências pip](https://pip.pypa.io/en/stable/cli/pip_check/).
- [Qt for Python](https://doc.qt.io/qtforpython-6/gettingstarted.html).
- [Conversão sRGB de referência](https://www.w3.org/TR/css-color-4/#color-conversion-code).
- [Resposta perceptual de LEDs e gama](https://learn.adafruit.com/led-tricks-gamma-correction/the-quick-fix).
- [Inicialização ASUS Aura USB de referência](https://github.com/CalcProgrammer1/OpenRGB/blob/master/Controllers/AsusAuraUSBController/AsusAuraUSBController/AsusAuraMainboardController.cpp).
- [Bandeja nativa Qt](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QSystemTrayIcon.html).
- [Interface hwmon do kernel Linux](https://docs.kernel.org/hwmon/sysfs-interface.html).
- [pySerial](https://pyserial.readthedocs.io/en/latest/pyserial_api.html).
- [XDG Autostart](https://specifications.freedesktop.org/autostart/latest/).
- [Desktop Entry](https://specifications.freedesktop.org/desktop-entry/latest/).

Código próprio sob [MIT](LICENSE). pySerial conserva sua licença em
[wheels/PYSERIAL-LICENSE.txt](wheels/PYSERIAL-LICENSE.txt). Qt/PySide6 e Shiboken são
dependências externas com licenças próprias; consulte os avisos nos pacotes e as
[opções oficiais de licença do Qt](https://www.qt.io/licensing/).
Não são relicenciados como MIT pelo projeto. O subconjunto de fonte derivado de
Noto Sans CJK usa [SIL OFL](fonts/OFL.txt); veja [fonts/README.md](fonts/README.md).
Artes e marcas estão descritas em [assets/ARTWORK.md](assets/ARTWORK.md).
Não são distribuídos firmware, dumps ou instaladores Windows da fabricante.
