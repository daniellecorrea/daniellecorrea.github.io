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

Com Python 3, Git e os clones privados já atualizados com as permissões existentes, execute na raiz do portfólio:

```sh
python3 scripts/update_metrics.py --vitrine-repo ../vitrine-smart --movij-repo ../movij-football-tracker
python3 scripts/update_metrics.py --check
```

O cálculo usa os refs locais `origin/deploy/render-wa-bundle` e `origin/main` com histórico completo. Ele não faz fetch, não executa o código dos projetos e não consulta produção. Revise e versione só os agregados públicos de `data/metrics.json` (use `--out` para outro caminho). A página carrega esse JSON; se ele não estiver disponível, mostra o recorte HTML original, datado.

O GitHub Actions valida o esquema, as somas e a taxa de falha em pushes para `main`, PRs e execuções manuais. Ele não recalcula a partir de repositórios privados, que não são acessíveis ao token padrão do portfólio. A avaliação de manutenção usa evidências versionadas e lacunas observáveis, sem atribuir pontuação, cobertura de código ou taxa de acerto.
