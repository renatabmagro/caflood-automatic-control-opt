# CAFlood Automatic Control

Este projeto oferece duas formas de executar o CAFlood em Docker:

1. **Execução sem otimização:** o controlador legado executa as combinações
   de parâmetros informadas em um CSV, uma após a outra.
2. **Execução com otimização:** o otimizador DEAP/NSGA-II avalia valores de
   `Roughness Global` e busca um compromisso entre Moran global e o desvio
   padrão do LISA.

## Requisitos

- Docker instalado e em execução.
- Dados do cenário: arquivo de configuração do CAFlood e todos os arquivos
  referenciados por ele.
- Use a plataforma `linux/amd64`: o executável CAFlood incluído é um binário
  Linux x86_64. No macOS, o Docker Desktop pode executá-lo por emulação.

Execute os comandos abaixo a partir da raiz deste repositório.

## 1. Execução sem otimização

O [dockerfile](./dockerfile) compila o controlador legado `autocaflood` e o
define como ponto de entrada. O programa recebe quatro argumentos:

```text
autocaflood <pasta_de_entrada> <arquivo_de_configuracao> <csv_de_parametros> <pasta_de_saida>
```

O CSV de parâmetros lista valores para `Roughness Global` e `Elevation ASCII`.
O exemplo [Examples/data.csv](./Examples/data.csv) contém três valores de
roughness e um DEM; assim, gera três simulações. O controlador altera o arquivo
de configuração do cenário durante a execução. Use uma cópia do cenário para
preservar os arquivos originais.

Construa a imagem:

```sh
docker build --platform linux/amd64 -f dockerfile -t caflood-legacy .
```

Execute o exemplo EAT8a usando uma cópia de seus dados:

```sh
cp -R EAT8a EAT8a-legacy-run
mkdir -p o

docker run --rm --platform linux/amd64 \
  -v "$PWD:/app" \
  -w /app \
  caflood-legacy \
  /app/EAT8a-legacy-run/ \
  eat8a.csv \
  /app/Examples/data.csv \
  o/
```

As simulações são gravadas em subpastas de `o/`. A pasta de saída principal
precisa existir antes da execução. Use um nome curto para ela: o controlador
legado usa buffers de tamanho fixo para montar os caminhos. Para rodar
novamente, use novas pastas de entrada e saída, pois o controlador não
reutiliza diretórios de simulação existentes.

## 2. Execução com otimização

O [Dockerfile.optimizer](./Dockerfile.optimizer) instala as dependências Python
e executa `optimizer.cli`. O arquivo YAML define o cenário, o parâmetro, os
limites, a população, as gerações, a seed e os caminhos de saída.

Construa a imagem:

```sh
docker build --platform linux/amd64 \
  -f Dockerfile.optimizer \
  -t caflood-optimizer .
```

Antes de executar, copie o YAML do cenário para preservar sua configuração e
defina uma pasta de saída nova e vazia. Os caminhos relativos do YAML são
resolvidos em relação à pasta onde ele está. Por exemplo:

```sh
cp EAT8a/optimizer.yaml EAT8a/optimizer-workstation.yaml
```

Edite `EAT8a/optimizer-workstation.yaml` para apontar `output_dir` e
`result_file` para a pasta dessa execução, por exemplo:

```yaml
scenario:
  output_dir: ../output-eat8a-workstation
  result_file: ../output-eat8a-workstation/result.json
```

Então execute:

```sh
docker run --rm --platform linux/amd64 \
  -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/EAT8a/optimizer-workstation.yaml \
  --caflood /app/caflood
```

O otimizador executa as avaliações sequencialmente. A configuração
[EAT8a/optimizer.yaml](./EAT8a/optimizer.yaml) é um teste rápido com população
4 e uma geração. Ajuste esses valores considerando o tempo de execução e os
recursos disponíveis.

O diretório de saída deve estar vazio. Se já contiver arquivos, o programa
interrompe a execução para evitar misturar resultados. Ao final, a pasta
contém `result.json`, `selected_solution.json`, `pareto_front.json`, gráficos
e os artefatos das avaliações. O pós-processamento também cria uma pasta para
a solução selecionada, com mapa de profundidade e relatório.

Se a otimização terminou, mas o pós-processamento ainda não criou os artefatos
da solução selecionada, execute somente essa etapa. O diretório final do
cenário ainda não pode existir:

```sh
docker run --rm --platform linux/amd64 \
  -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/EAT8a/optimizer-workstation.yaml \
  --caflood /app/caflood \
  --postprocess-only
```

## Estrutura do projeto

- [optimizer/](./optimizer/): configuração, algoritmo, execução do CAFlood,
  métricas e pós-processamento.
- [EAT8a/](./EAT8a/): cenário de exemplo para o otimizador.
- [OPERACAO_OTIMIZADOR.md](./OPERACAO_OTIMIZADOR.md): guia operacional
  detalhado, incluindo configuração de outros cenários.

O fluxo legado usa CSV de parâmetros e não calcula métricas de otimização. O
fluxo otimizado usa YAML e não lê `Examples/data.csv`.
