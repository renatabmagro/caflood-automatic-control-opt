# Operacao do CAFlood com otimizacao DEAP

## 1. Objetivo

O pipeline executa o CAFlood para diferentes valores de `Roughness Global` e
usa o DEAP/NSGA-II para encontrar uma solucao multiobjetivo:

- maximizar o Global Moran;
- minimizar o desvio-padrao do LISA.

O CAFlood continua recebendo sua configuracao no formato CSV. O algoritmo
genetico e configurado separadamente em YAML. O arquivo legado
`Examples/data.csv` nao e usado pelo otimizador.

## 2. O que e fixo e o que muda

`EAT8a/` e somente um conjunto de dados de exemplo. Ele nao e um requisito
estrutural do otimizador e nao deve ser sobrescrito para executar outra bacia.

O codigo comum e a imagem Docker ficam na raiz do projeto. Cada bacia,
evento, DEM ou resolucao deve ter seu proprio diretorio contendo todos os
arquivos que o respectivo CSV do CAFlood referencia. O YAML desse cenario
aponta para esses arquivos e define a pasta de resultados.

Esta e a estrutura atualmente existente no repositorio:

```text
caflood_automatic_control-main/
├── EAT8a/                         # cenario de exemplo validado
├── Examples/                      # arquivos do controlador legado
├── optimizer/                     # codigo compartilhado
├── output-eat8a-optimization/     # resultados de execucao
├── caflood                       # executavel compartilhado
└── Dockerfile.optimizer           # imagem compartilhada
```

Para adicionar uma nova bacia sem alterar EAT8a, crie inicialmente uma pasta
de cenario na raiz, por exemplo `RioYi_100m/`. Uma organizacao futura
opcional poderia agrupar esses diretorios em `scenarios/` e os resultados em
`outputs/`, mas essa estrutura ainda nao existe e nao e necessaria para usar
o otimizador.

Tambem e possivel manter os cenarios fora do repositorio, desde que a pasta
seja incluida em um volume Docker, conforme descrito na secao 11.

## 3. Componentes

```text
caflood_automatic_control-main/
├── caflood
├── Dockerfile.optimizer
├── requirements-optimizer.txt
├── optimizer/
│   ├── config.py
│   ├── runner.py
│   ├── metrics.py
│   ├── optimize.py
│   ├── postprocess.py
│   └── cli.py
├── validate_optimizer.py
└── EAT8a/                 # apenas exemplo
    ├── eat8a.csv
    ├── optimizer.yaml
    ├── test8DEMFinal.asc
    ├── RainBC.csv
    ├── InflowBC.csv
    ├── WDraster.csv
    ├── VELraster.csv
    ├── WLpoints.csv
    └── VELpoints.csv
```

### `eat8a.csv`

E a entrada do executavel CAFlood. Define o DEM, os eventos, o tempo de
simulacao, os arquivos de entrada e o valor atual de `Roughness Global`.

### `optimizer.yaml`

Define o experimento do algoritmo genetico:

- evento e DEM;
- pasta e arquivo de entrada;
- pasta e arquivo de resultados;
- parametro otimizado;
- intervalo do parametro;
- modo continuo ou discreto;
- tamanho da populacao;
- numero de geracoes;
- seed.

## 4. Configuracao YAML

Exemplo atual de EAT8a:

```yaml
scenario:
  event: EAT8a
  dem: test8DEMFinal
  input_dir: .
  input_file: eat8a.csv
  output_dir: ../output-eat8a-optimization
  result_file: ../output-eat8a-optimization/result.json

optimization:
  parameter:
    name: Roughness Global
    mode: continuous
    values: [0.040, 0.055]
  population_size: 4
  generations: 1
  seed: 42
```

Os caminhos relativos sao resolvidos em relacao a pasta que contem o YAML.
Assim, no exemplo, `input_dir: .` significa a pasta `EAT8a/`. Para outra
bacia, `input_dir: .` significa a pasta do novo cenario; o YAML nao deve
continuar apontando para `EAT8a/`.

### Roughness continuo

```yaml
mode: continuous
values: [0.040, 0.055]
```

O algoritmo pode gerar qualquer valor dentro do intervalo, por exemplo
`0.047381`.

### Roughness discreto

```yaml
mode: discrete
values: [0.030, 0.035, 0.050]
```

Nesse modo, somente os valores listados podem ser avaliados.

O tamanho da populacao deve ser um multiplo de quatro, por exemplo `4`, `8`,
`12` ou `16`.

## 5. Docker no macOS

O executavel `caflood` incluido e um binario Linux x86_64. Por isso, no macOS,
incluindo Apple Silicon, use sempre `--platform linux/amd64`.

A imagem instala Python, DEAP, ESDA/PySAL, Rasterio, Matplotlib, PyYAML e as
bibliotecas nativas necessarias.

A partir da raiz do projeto:

```bash
cd /path/to/caflood_automatic_control-main
```

Construa a imagem:

```bash
docker build \
  --platform linux/amd64 \
  -f Dockerfile.optimizer \
  -t caflood-optimizer .
```

Verifique:

```bash
docker image inspect caflood-optimizer \
  --format '{{.Os}}/{{.Architecture}}'
```

Resultado esperado:

```text
linux/amd64
```

Teste as dependencias:

```bash
docker run --rm \
  --platform linux/amd64 \
  --entrypoint python \
  caflood-optimizer \
  -c "import rasterio, yaml, deap, esda, matplotlib; print('dependencias OK')"
```

## 6. Executar o exemplo EAT8a

O comando deve ser executado a partir de
`caflood_automatic_control-main/`:

```bash
docker run --rm \
  --platform linux/amd64 \
  -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/EAT8a/optimizer.yaml \
  --caflood /app/caflood
```

O YAML atual e um smoke test com quatro individuos e uma geracao. Para uma
execucao maior, altere:

```yaml
population_size: 12
generations: 10
```

Use uma nova pasta de saida para cada execucao:

```yaml
output_dir: ../output-eat8a-complete
result_file: ../output-eat8a-complete/result.json
```

Antes de executar:

```bash
rm -rf output-eat8a-complete
```

Uma pasta de saida existente e nao vazia e rejeitada para impedir reutilizacao
silenciosa de resultados.

## 7. Funcionamento da avaliacao

Para cada individuo, o pipeline:

1. cria uma pasta propria;
2. copia todos os arquivos do cenario;
3. gera uma copia individual do CSV do CAFlood;
4. altera `Roughness Global`, `Simulation Name` e `Short Name`;
5. executa o CAFlood;
6. localiza o raster `*_WDraster_PEAK.asc`;
7. calcula Global Moran e LISA;
8. grava `evaluation.json`, stdout e stderr.

Estrutura:

```text
output-eat8a-optimization/
└── generation_0000/
    └── individual_0000_0.049591/
        ├── input/
        ├── output/
        ├── caflood.stdout.log
        ├── caflood.stderr.log
        └── evaluation.json
```

## 8. Resultados

Ao final:

```text
output-eat8a-optimization/
├── result.json
├── selected_solution.json
├── pareto_front.json
├── result.csv
├── pareto_front.png
├── objective_evolution.png
├── optimizer.yaml
└── EAT8a/
    └── test8DEMFinal/
        ├── selected_input/
        ├── selected_output/
        ├── selected_depth_map.png
        ├── selected_metrics.csv
        └── selected_report.json
```

`selected_solution.json` contem o parametro escolhido, as duas metricas, a
pasta da avaliacao e a regra de selecao.

Quando existem varias solucoes nao dominadas, a selecao usa a maior soma de:

- Global Moran normalizado;
- LISA invertido e normalizado.

## 9. Pos-processamento isolado

Se a otimizacao terminou, mas houve erro somente na geracao de mapas ou
relatorios, nao e necessario repetir as simulacoes:

```bash
docker run --rm \
  --platform linux/amd64 \
  -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/EAT8a/optimizer.yaml \
  --caflood /app/caflood \
  --postprocess-only
```

## 10. Validacao

```bash
docker run --rm \
  --platform linux/amd64 \
  -v "$PWD:/app" \
  --entrypoint python \
  caflood-optimizer \
  /app/validate_optimizer.py \
  --selected-solution /app/output-eat8a-optimization/selected_solution.json \
  --report-file /app/output-eat8a-optimization/validation_report.json
```

O resultado esperado e `True`.

## 11. Usar outras bacias, eventos, DEMs ou resolucoes

Cada cenario deve ter uma pasta propria contendo todos os arquivos referenciados
no CSV do CAFlood.

Exemplo de novo cenario independente, criado na raiz do repositorio sem
alterar `EAT8a/`:

```text
RioYi_100m/
├── optimizer.yaml
├── config_rioyi_100m.csv
├── dem_rioyi_100m.asc
├── RainBC.csv
├── InflowBC.csv
├── WDraster.csv
├── VELraster.csv
├── WLpoints.csv
└── VELpoints.csv
```

Se posteriormente for adotada a organizacao opcional por `scenarios/`, o
mesmo cenario podera ser movido para:

```text
scenarios/
└── RioYi_100m/
    ├── optimizer.yaml
    ├── config_rioyi_100m.csv
    ├── dem_rioyi_100m.asc
    ├── RainBC.csv
    ├── InflowBC.csv
    ├── WDraster.csv
    ├── VELraster.csv
    ├── WLpoints.csv
    └── VELpoints.csv
```

O CSV precisa referenciar os nomes corretos:

```text
Elevation ASCII, dem_rioyi_100m.asc
Rain Event CSV, RainBC.csv
Inflow Event CSV, InflowBC.csv
```

Crie um YAML na mesma pasta:

```yaml
scenario:
  event: RioYi
  dem: 100m
  input_dir: .
  input_file: config_rioyi_100m.csv
  output_dir: ../output-rioyi-100m
  result_file: ../output-rioyi-100m/result.json

optimization:
  parameter:
    name: Roughness Global
    mode: continuous
    values: [0.010, 0.100]
  population_size: 12
  generations: 10
  seed: 42
```

Os valores `0.010` e `0.100` sao apenas um exemplo. Use limites coerentes
com o experimento que deseja reproduzir.

Se o cenario for movido posteriormente para `scenarios/RioYi_100m/`, altere
os dois caminhos de saida para:

```yaml
  output_dir: ../../outputs/rioyi_100m
  result_file: ../../outputs/rioyi_100m/result.json
```

### Comando para o novo cenario

Depois de construir a imagem, execute a partir da raiz atual do projeto,
`caflood_automatic_control-main/`:

```bash
docker run --rm \
  --platform linux/amd64 \
  -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/RioYi_100m/optimizer.yaml \
  --caflood /app/caflood
```

O caminho `/app/RioYi_100m/optimizer.yaml` corresponde ao caminho local
`RioYi_100m/optimizer.yaml` dentro do volume montado. Se o cenario estiver
em `scenarios/`, substitua esse caminho por
`/app/scenarios/RioYi_100m/optimizer.yaml`.

Se os cenarios ficarem fora da raiz do repositorio, monte a pasta de cenarios
separadamente:

```bash
docker run --rm --platform linux/amd64 \
  -v "$PWD:/app" \
  -v "/caminho/local/cenarios:/scenarios:ro" \
  caflood-optimizer \
  --config /scenarios/RioYi_100m/optimizer.yaml \
  --caflood /app/caflood
```

Nesse caso, os caminhos relativos do YAML sao resolvidos dentro da pasta
montada em `/scenarios`. O `output_dir` deve apontar para uma pasta gravavel,
por exemplo usando caminhos absolutos no YAML:

```yaml
  output_dir: /app/outputs/rioyi_100m
  result_file: /app/outputs/rioyi_100m/result.json
```

### O que precisa mudar em cada novo caso

1. Criar uma pasta para o evento/DEM.
2. Copiar para ela o CSV do CAFlood e todos os arquivos referenciados por ele.
3. Conferir `Elevation ASCII`, `Rain Event CSV`, `Inflow Event CSV`,
   `WDraster.csv` e `VELraster.csv`.
4. Criar um YAML nessa pasta.
5. Alterar `event` e `dem`.
6. Alterar `input_file`.
7. Definir `output_dir` e `result_file` unicos.
8. Definir o intervalo do roughness.
9. Escolher `population_size`, `generations` e `seed`.
10. Executar o mesmo comando, trocando apenas o caminho de `--config`.

Nao e necessario alterar o `Dockerfile`, o codigo Python ou
`Examples/data.csv` para cada novo cenario. EAT8a permanece intacto como
conjunto de dados de exemplo.

## 12. Executar varios cenarios

Use um YAML e uma pasta de saida diferentes para cada combinacao:

```bash
docker run --rm --platform linux/amd64 -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/RioYi_100m/optimizer.yaml \
  --caflood /app/caflood

docker run --rm --platform linux/amd64 -v "$PWD:/app" \
  caflood-optimizer \
  --config /app/RioYi_30m/optimizer.yaml \
  --caflood /app/caflood
```

Nunca use a mesma pasta `output_dir` para eventos ou resolucoes diferentes.

## 13. Acompanhamento

Em outro terminal:

```bash
docker ps
docker stats
```

Para listar simulacoes:

```bash
find output-eat8a-optimization \
  -type d -name 'individual_*' -print | sort
```

Para listar rasters:

```bash
find output-eat8a-optimization \
  -type f -name '*WDraster_PEAK.asc' -print | sort
```

`evaluation.json` so e criado depois que o CAFlood termina e as metricas sao
calculadas. Durante a simulacao, o progresso deve ser acompanhado pelos
diretorios, rasters, logs e `docker stats`.

## 14. Comparacao com o experimento legado DEAP

O resultado legado de `2016_100m` pode ser comparado usando:

```bash
docker run --rm \
  --platform linux/amd64 \
  -v "$PWD:/app" \
  -v "$PWD/../deap-felipe:/app/deap-felipe:ro" \
  --entrypoint python \
  caflood-optimizer \
  /app/validate_optimizer.py \
  --selected-solution /app/output-eat8a-optimization/selected_solution.json \
  --legacy-pickle /app/deap-felipe/results-deap-teste1/2016_100m/dados_Yi_2016.pickle \
  --report-file /app/output-eat8a-optimization/validation_report.json
```

O relatorio compara roughness, Global Moran e LISA com o individuo legado de
roughness mais proximo.

## 15. Problemas comuns

### `read-only file system`

E um problema do armazenamento interno do Docker Desktop. Reinicie o Docker
Desktop. Se persistir, use **Troubleshoot -> Clean / Purge data** antes de
tentar reconstruir a imagem.

### `No selected depth raster found`

Confirme se existe um arquivo terminado em:

```text
_WDraster_PEAK.asc
```

Verifique tambem se a imagem Docker foi reconstruida depois de uma alteracao
no codigo.

### Nenhum arquivo aparece no diretorio esperado

Confirme que o terminal esta em:

```text
caflood_automatic_control-main/
```

O volume `-v "$PWD:/app"` monta exatamente o diretorio atual em `/app`.

### Saida ja existente

Use uma nova pasta de resultados ou remova a pasta anterior somente se tiver
certeza de que os resultados nao serao necessarios:

```bash
rm -rf output-novo-cenario
```
