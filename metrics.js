(() => {
  const integer = new Intl.NumberFormat('pt-BR', { useGrouping: 'always' });
  const format = value => integer.format(value);
  const percent = (value, digits) => new Intl.NumberFormat('pt-BR', {
    style: 'percent', minimumFractionDigits: digits, maximumFractionDigits: digits,
  }).format(value);
  const scopes = ['private', 'public'];
  const channelNames = { telegram: 'Telegram', whatsapp: 'WhatsApp', instagram: 'Instagram',
    facebook: 'Facebook', pinterest: 'Pinterest' };
  const metrics = { tests: 'Testes automatizados', markdown: 'Arquivos Markdown', commits: 'Commits',
    workflows: 'Pipelines de CI/CD' };
  const previewSize = 6;

  function element(tag, className, label) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (label !== undefined) node.textContent = label;
    return node;
  }

  function bar(width, color) {
    const segment = element('span', 'bar-fill');
    segment.style.setProperty('--share', `${width * 100}%`);
    segment.dataset.color = color;
    return segment;
  }

  function track(...segments) {
    const node = element('div', 'bar-track');
    node.setAttribute('aria-hidden', 'true');
    node.append(...segments);
    return node;
  }

  function bindGroup(container, attribute, onChange) {
    const buttons = [...container.querySelectorAll(`button[data-${attribute}]`)];
    buttons.forEach(button => button.addEventListener('click', () => {
      buttons.forEach(item => item.setAttribute('aria-pressed', String(item === button)));
      onChange(button.getAttribute(`data-${attribute}`));
    }));
  }

  function setupTable() {
    const filters = document.querySelector('#table-filters');
    const groups = document.querySelectorAll('.metrics-table tbody[data-scope]');
    bindGroup(filters, 'table-scope', scope => {
      groups.forEach(group => { group.hidden = scope !== 'all' && group.dataset.scope !== scope; });
    });
    filters.hidden = false;
  }

  function setupRanking(projects) {
    const ranking = document.querySelector('#ranking');
    const list = document.querySelector('#rank-list');
    const status = document.querySelector('#rank-status');
    const more = ranking.querySelector('.rank-more');
    let metric = 'tests';
    let scope = 'all';
    let expanded = false;

    function draw() {
      const ranked = projects.filter(project => scope === 'all' || project.scope === scope)
        .sort((a, b) => b[metric] - a[metric] || a.name.localeCompare(b.name, 'pt-BR'));
      const max = ranked[0]?.[metric] || 1;
      const visible = expanded ? ranked : ranked.slice(0, previewSize);
      list.replaceChildren(...visible.map((project, index) => {
        const row = element('li', 'rank-row');
        const meta = element('div', 'rank-meta');
        meta.append(element('span', 'rank-name', project.name));
        if (project.scope === 'public') {
          meta.append(element('code', 'sha', project.sha), element('span', 'scope-badge public', 'Público'));
        }
        if (index < 3 && project[metric] > 0) {
          row.classList.add('rank-top');
          if (index === 0) {
            row.classList.add('rank-leader');
            meta.append(element('span', 'leader-badge', 'Maior volume'));
          }
        }
        row.append(meta, element('strong', 'rank-value', format(project[metric])),
          track(bar(project[metric] / max, project.scope)));
        return row;
      }));
      status.textContent = ranked.length
        ? `${metrics[metric]} · ${visible.length} de ${ranked.length} projetos`
        : 'Nenhum projeto neste grupo.';
      more.hidden = ranked.length <= previewSize;
      more.textContent = expanded ? 'Mostrar menos' : `Ver todos os ${ranked.length} projetos`;
      more.setAttribute('aria-expanded', String(expanded));
    }

    bindGroup(ranking, 'metric', value => { metric = value; draw(); });
    bindGroup(ranking, 'rank-scope', value => { scope = value; expanded = false; draw(); });
    more.addEventListener('click', () => { expanded = !expanded; draw(); });
    draw();
    ranking.hidden = false;
  }

  function fact(label, value) {
    const item = element('div');
    item.append(element('dt', '', label), element('dd', '', value));
    return item;
  }

  function metricRow(label, value, ...segments) {
    const row = element('li');
    row.append(element('span', 'bar-label', label), value, track(...segments));
    return row;
  }

  function showOperation(op) {
    const attempts = op.sent + op.failed;
    if (!attempts) return;
    const rate = op.sent / attempts;
    const legend = document.querySelector('#operation-legend');
    document.querySelector('#success-arc').setAttribute('stroke-dasharray', `${rate * 100} 100`);
    document.querySelector('#success-rate').textContent = percent(rate, 2);
    legend.append(
      element('strong', 'legend-sent', `${format(op.sent)} envios · ${percent(rate, 2)} de sucesso`),
      element('span', 'legend-failed', `${format(op.failed)} falhas`));
    const channelColors = ['public', 'sky', 'violet'];
    const channels = Object.entries(op.channels).sort((a, b) => b[1] - a[1]);
    document.querySelector('#channel-bars').replaceChildren(...channels.map(([key, value], index) => {
      const share = value / (op.sent || 1);
      const row = metricRow(channelNames[key] ?? key, element('strong', 'bar-value',
        `${format(value)} · ${percent(share, 1)}`), bar(share, channelColors[index % channelColors.length]));
      if (value > 0 && value === channels[0][1]) row.classList.add('channel-leader');
      return row;
    }));
    const date = iso => iso.split('-').reverse().join('/');
    document.querySelector('#operation-stats').append(
      fact('Produtos distintos identificados', format(op.items)),
      fact('Envios sem identificador', format(op.without_id)),
      fact('Período dos registros', `${date(op.first)} a ${date(op.last)}`));
    document.querySelector('#operation-visuals').hidden = false;
    document.querySelector('#operation-details').open = false;
  }

  function showComparison(data, projects) {
    const privateCount = format(Object.keys(data.private).length);
    const publicCount = format(Object.keys(data.public).length);
    document.querySelector('#scope-repos').textContent =
      `Os gráficos comparam ${privateCount} repositórios privados e ${publicCount} públicos. ` +
      `Os ${format(data.portfolio_repos)} repositórios de portfólio entram só no total de repositórios.`;
    document.querySelector('#scope-bars').append(...Object.entries(metrics).map(([key, label]) => {
      const totals = { private: 0, public: 0 };
      projects.forEach(project => { totals[project.scope] += project[key]; });
      const sum = totals.private + totals.public || 1;
      const values = element('span', 'comparison-values');
      values.append(
        element('span', 'private-value', `${format(totals.private)} privados`),
        element('span', 'public-value', `${format(totals.public)} públicos`));
      return metricRow(label, values, bar(totals.private / sum, 'private'), bar(totals.public / sum, 'public'));
    }));

    const groups = Object.entries(data.mentoring).sort((a, b) => b[1] - a[1]);
    const total = groups.reduce((sum, [, count]) => sum + count, 0);
    document.querySelector('#mentoring-total').textContent = total
      ? `Acompanhei ${format(total)} pessoas nas organizações abaixo.` : 'Nenhum registro de mentoria.';
    document.querySelector('#mentoring-bars').append(...groups.map(([name, count]) =>
      metricRow(name, element('strong', 'bar-value', format(count)), bar(count / (total || 1), 'violet'))));
    document.querySelector('#metrics-pair').hidden = false;
  }

  async function load() {
    setupTable();
    const status = document.querySelector('#rank-status');
    status.textContent = 'Carregando os dados…';
    try {
      const response = await fetch('data/metrics.json');
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      const projects = scopes.flatMap(scope =>
        Object.entries(data[scope]).map(([repo, row]) => ({
          ...row, scope,
          name: scope === 'public' ? repo : 'Código privado',
        })));
      showOperation(data.operation);
      showComparison(data, projects);
      setupRanking(projects);
    } catch {
      status.replaceChildren(
        'Não foi possível carregar os gráficos. Consulte a ',
        element('a', '', 'tabela por repositório'), '.');
      status.querySelector('a').href = '#tabela';
    }
  }

  load();
})();
