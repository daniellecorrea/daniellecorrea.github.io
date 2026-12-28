# Portfólio de Danielle Corrêa

Portfólio profissional com projetos de automação de testes, APIs Java e aplicações web. Os estudos de caso com código privado apresentam apenas resumos técnicos; os exemplos públicos incluem links para os repositórios.

**Site:** <https://daniellecorrea.github.io/>

## Executar localmente

Na raiz do repositório, execute:

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

Abra <http://127.0.0.1:8000/>. O site usa apenas HTML, CSS e JavaScript, sem instalação ou compilação. O GitHub Pages publica a raiz da branch `main`.

## Atualizar as métricas

Com os repositórios clonados lado a lado (histórico completo e `git fetch` feito), execute:

```sh
python3 scripts/update_metrics.py --repos .. --profile ../daniellecorrea
python3 scripts/update_metrics.py --check
python3 -B -m unittest discover -s scripts
```

O `--profile` exige que o README de perfil tenha os marcadores `<!-- metrics:NOME -->` e `<!-- /metrics:NOME -->` para `mentoring`, `table` e `operation`; se faltar algum, nada é gravado.

O script mede os commits dos refs remotos, grava `data/metrics.json` e reescreve os blocos marcados em `index.html`, `metricas.html` e no README de perfil. A CI confere se as páginas batem com o JSON; ela não acessa os repositórios privados.
