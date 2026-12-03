# Treino: colocar um provedor no ProvNOC do zero

Exercício para aprender, na mão, o que se faz para começar a atender um provedor. Usa os roteadores MikroTik do laboratório de Altamira, mas num **provedor novo e vazio**, chamado `treino`, como se fosse um cliente chegando.

Leva uns 30 minutos. Ao final, **o passo 10 devolve o laboratório para o provedor de Altamira**, que é o da apresentação. Não pule esse passo.

| Na vida real | No treino |
|---|---|
| Vocês criam o provedor e o primeiro usuário | Passo 1 |
| O gestor do provedor monta a equipe | Passo 2 |
| O desenho da rede entra por planilha, Zabbix, ERP ou LLDP | Passo 3, com a planilha `rede-treino.csv` |
| O provedor instala o coletor numa máquina dentro da rede dele | Passos 4 a 6: o coletor do laboratório passa a trabalhar para o `treino` |
| O técnico libera o SNMP (só leitura) nos equipamentos | Passo 7: já está feito nos roteadores; você só confere |
| A equipe recebe os avisos no Telegram ou e-mail | Passo 8 (opcional) |
| O sistema vigia sozinho | Passo 9: derrubar uma porta e ver o chamado |

---

## Passo 0: ligar tudo

Abra o **Docker Desktop** e espere ele dizer que está rodando. Depois, no terminal do VS Code (terminal 1):

```powershell
cd C:\Users\jorra\provnoc\provnoc
docker start provnoc-db-1 provnoc-altamira
cd backend
$env:ENABLE_SIMULATION="true"; $env:SCHEDULER_ENABLED="false"; $env:BACKUP_ENABLED="false"; $env:SCHEDULER_INTERVAL="15"
..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Deixe esse terminal aberto. Os roteadores levam de 3 a 5 minutos para ligar.

## Passo 1: criar o provedor e o primeiro usuário

Abra um **segundo terminal** (botão **+** no painel do terminal):

```powershell
cd C:\Users\jorra\provnoc\provnoc\backend
..\.venv\Scripts\python -m app.cli provedor-criar treino --nome "Provedor Treino"
..\.venv\Scripts\python -m app.cli criar-usuario gestor.treino --nome "Gestor do Treino" --perfil gestor --provedor treino
```

O segundo comando pede a senha duas vezes; nada aparece enquanto você digita, é normal. Anote a senha.

## Passo 2: entrar e montar a equipe

1. Abra http://127.0.0.1:8000/app e entre com `gestor.treino`.
2. Repare: o painel está **vazio**. Não há equipamentos, chamados nem coletor. É assim que todo provedor começa.
3. No menu, **Usuários e perfis**: crie `noc.treino` (perfil NOC) e `tecnico.treino` (perfil técnico). Clique em **Criar usuário** para cada um.

## Passo 3: ensinar ao sistema como é a rede

1. No menu, **Importar topologia**.
2. Escolha o arquivo `lab\altamira\treino\rede-treino.csv`. É uma planilha com o roteador de borda, dois POPs, duas OLTs e três caixas com clientes. Abra a planilha no VS Code e veja como ela é: cada linha é um equipamento, e a coluna `pai` diz em quem ele está ligado.
3. Clique em **Analisar**. O sistema mostra a prévia: 8 equipamentos para criar e nenhum erro.
4. Clique em **Confirmar importação**.
5. Vá em **Topologia**: a árvore da rede apareceu. Os equipamentos ainda não têm medição, porque ninguém está medindo.

## Passo 4: registrar o coletor

1. No menu, **Coleta e coletores**.
2. Dê o nome `treino-gerencia` e clique em **Registrar coletor**.
3. Aparece uma **chave** (token). **Ela só aparece uma vez**: copie agora.

## Passo 5: "instalar" o coletor com a chave

Num provedor de verdade, essa chave vai para o arquivo de configuração do coletor, na máquina dentro da rede dele. No laboratório, esse arquivo é o `lab\altamira\agente.env`.

1. Abra `lab\altamira\agente.env` no VS Code.
2. Na linha `PROVNOC_COLLECTOR_TOKEN=`, apague a chave antiga e cole a nova, depois do `=`.
3. Salve.

## Passo 6: fazer o coletor trocar de provedor

O coletor do laboratório ainda está trabalhando para Altamira, com a chave antiga. Para ele largar essa chave e ler a nova, revogue a de Altamira:

1. Saia (**Sair**) e entre com `gestor.altamira` (a senha que o `seed-altamira` mostrou quando criou o provedor; ela não fica no repositório).
2. **Coleta e coletores** → na linha `altamira-gerencia`, clique em **Revogar** e confirme.
3. Saia e entre de novo com `gestor.treino`.
4. Em cerca de 1 minuto, **Coleta e coletores** mostra o `treino-gerencia` com sinal, e o painel fica verde.

Num provedor de verdade não existe este passo: cada provedor tem a própria máquina com o próprio coletor.

## Passo 7: conferir o SNMP nos equipamentos

O SNMP é como o ProvNOC "lê" o estado de cada equipamento. Nos roteadores do laboratório ele já está configurado. Para ver como é:

1. Abra http://127.0.0.1:8091 (a tela do roteador BORDA-01). O usuário é `admin` e a senha está no arquivo `lab\altamira\.env`, depois de `ALTAMIRA_SENHA=`.
2. Vá em **IP → SNMP → Communities**. A comunidade `provnoc-lab-ro` é **só leitura** e aceita apenas a rede do coletor (`10.255.0.0/24`). A `public`, que vem de fábrica, está desligada.

É isso que o técnico de um provedor configura em cada roteador e OLT.

## Passo 8 (opcional): avisos no celular

Em **Notificações** → **Alterar destino**, coloque o grupo do Telegram ou o e-mail da equipe e clique em **Enviar teste**. Atenção: as mensagens são de verdade.

## Passo 9: derrubar e ver o chamado

1. Na tela do roteador (http://127.0.0.1:8091), **Interfaces** → na linha da `ether2`, clique em **D**.
2. Entre com `noc.treino` e vá em **Incidentes**. Em cerca de 45 segundos aparece o chamado: causa **POP-CENTRO**, **75 clientes** (as duas caixas do Centro, 40 + 35, como está na planilha).
3. Na tela do roteador, clique em **E** na `ether2`. Em cerca de 40 segundos o chamado fica **Resolvido**.
4. Abra o chamado e clique em **Fechar**.

## Passo 10: devolver o laboratório para Altamira (obrigatório)

No segundo terminal:

```powershell
cd C:\Users\jorra\provnoc\provnoc\backend
..\.venv\Scripts\python ..\lab\altamira\preparar.py
```

O comando cria uma chave nova para Altamira e grava no `agente.env`. Depois:

1. Entre com `gestor.treino` → **Coleta e coletores** → na linha `treino-gerencia`, **Revogar**.
2. Em cerca de 1 minuto o coletor volta para Altamira. Confira entrando com `noc.altamira`: em **Coleta e coletores**, o `altamira-gerencia` aparece com sinal.

Se quiser desligar o provedor de treino depois (ele para de aparecer e de ser coletado):

```powershell
..\.venv\Scripts\python -m app.cli provedor-desativar treino
```
