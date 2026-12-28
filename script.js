const menu = document.querySelector('#menu');
const menuToggle = document.querySelector('.menu-toggle');
const mobile = window.matchMedia('(max-width: 45rem)');

function setMenu(open) {
  menu.hidden = mobile.matches && !open;
  menuToggle.setAttribute('aria-expanded', String(mobile.matches && open));
}

function syncMenu() {
  const focusInside = menu.contains(document.activeElement);
  const focusOnToggle = document.activeElement === menuToggle;
  menuToggle.hidden = !mobile.matches;
  setMenu(false);

  if (mobile.matches && focusInside) menuToggle.focus();
  if (!mobile.matches && focusOnToggle) menu.querySelector('a').focus();
}

menuToggle.addEventListener('click', () => {
  setMenu(menuToggle.getAttribute('aria-expanded') === 'false');
});
mobile.addEventListener('change', syncMenu);
syncMenu();

menu.addEventListener('click', event => {
  const link = event.target.closest('a[href^="#"]');
  if (!link || !mobile.matches) return;

  const destination = document.getElementById(link.hash.slice(1));
  setMenu(false);
  if (destination) {
    destination.tabIndex = -1;
    destination.focus({ preventScroll: true });
  } else {
    menuToggle.focus();
  }
});

document.querySelector('.site-header').addEventListener('keydown', event => {
  if (event.key === 'Escape' && menuToggle.getAttribute('aria-expanded') === 'true') {
    setMenu(false);
    menuToggle.focus();
  }
});

const filters = document.querySelector('.filters');
const buttons = [...filters.querySelectorAll('button[data-filter]')];
const cases = [...document.querySelectorAll('.case[data-categories]')];
const status = document.querySelector('#project-status');

function filterCases(selected) {
  const category = selected.dataset.filter;
  let count = 0;
  buttons.forEach(button => button.setAttribute('aria-pressed', String(button === selected)));
  cases.forEach(project => {
    const visible = category === 'all' || project.dataset.categories.split(/\s+/).includes(category);
    project.classList.toggle('is-entering', visible && project.hidden);
    project.hidden = !visible;
    if (visible) count++;
  });

  status.textContent = count === 0 ? 'Nenhum projeto nesta categoria.'
    : count === 1 ? '1 projeto exibido.' : `${count} projetos exibidos.`;
}

filters.hidden = false;
status.hidden = false;
filterCases(buttons[0]);

filters.addEventListener('click', event => {
  const selected = event.target.closest('button[data-filter]');
  if (selected) filterCases(selected);
});

function revealLinkedCase(hash) {
  const target = cases.find(project => hash === `#${project.id}`);
  if (!target?.hidden) return null;
  filterCases(buttons[0]);
  return target;
}

document.querySelector('main').addEventListener('click', event => {
  const link = event.target.closest('a[href^="#"]');
  if (link) revealLinkedCase(link.hash);
});

window.addEventListener('hashchange', () => {
  revealLinkedCase(window.location.hash)?.scrollIntoView();
});

const metricNumber = new Intl.NumberFormat('pt-BR', { useGrouping: 'always' });
const metricPercent = new Intl.NumberFormat('pt-BR', { style: 'percent', minimumFractionDigits: 2 });
const metricDate = iso => iso.split('-').reverse().join('/');
const metricCount = value => {
  if (!Number.isSafeInteger(value) || value < 0) throw new TypeError('Contagem inválida');
  return metricNumber.format(value);
};
const metricRange = dates => dates.map(metricDate).join(' a ');
const metricChannelNames = { telegram: 'Telegram', whatsapp: 'WhatsApp', instagram: 'Instagram', pinterest: 'Pinterest' };
const metricControlNames = {
  database_failover: 'Failover para banco de reserva',
  weekly_backup: 'backup semanal',
  daily_backup: 'backup diário',
  daily_audit: 'auditoria diária',
  ai_rate_limit: 'limite de requisições de IA com disjuntor',
  delivery_watchdog: 'monitoramento de confirmações de entrega',
  raw_snapshots: 'Snapshots brutos antes da gravação',
  natural_hash: 'hash das partidas para evitar duplicatas',
  calendar_feed: 'feed iCalendar assinável'
};

function controlSummary(controls, names) {
  const selected = names.filter(name => {
    if (typeof controls[name] !== 'boolean') throw new TypeError('Controle inválido');
    return controls[name];
  });
  return selected.length ? `${selected.map(name => metricControlNames[name]).join('; ')}.` : 'Nenhum dos controles mapeados foi localizado.';
}

function describeMetrics({ vitrine, movij }) {
  const totals = Object.values(vitrine.tests).reduce((sum, suite) => ({
    definitions: sum.definitions + suite.definitions, files: sum.files + suite.files
  }), { definitions: 0, files: 0 });
  const describeTests = ({ definitions, files }, label) => `${metricCount(definitions)} ${label} em ${metricCount(files)} arquivos`;
  const { sent, failed, snapshots, without_id: withoutId, missing_days: missing, failure_rate_bps: rate } = vitrine.operation;
  const channels = Object.entries(metricChannelNames).filter(([name]) => Object.hasOwn(vitrine.operation.channels, name));
  const v = vitrine.evolution;
  const m = movij.evolution;
  const vitrineResilience = controlSummary(vitrine.controls, ['database_failover', 'weekly_backup', 'daily_audit', 'ai_rate_limit', 'delivery_watchdog']);
  const movijResilience = ['raw_snapshots', 'natural_hash', 'daily_backup', 'daily_audit'];
  return {
    vitrineTests: describeTests(totals, 'definições'),
    movijPytest: describeTests(movij.tests.pytest, 'definições pytest'),
    movijNode: describeTests(movij.tests.node, 'verificações Node.js'),
    vitrineWindow: snapshots ? `em ${metricCount(snapshots)} snapshots disponíveis de ${metricRange(vitrine.operation.range)} (BRT)` : 'sem snapshots disponíveis',
    movijWindow: movij.operation.range.length ? ` de ${metricRange(movij.operation.range)}` : '',
    channels: channels.length ? `Houve envios em ${metricCount(channels.length)} canais: ${channels.map(([key, name]) => `${name} (${metricCount(vitrine.operation.channels[key])})`).join(', ')}.` : 'Não há canais com envios registrados.',
    vitrineEvolution: `${metricCount(v.commits)} commits, ${metricCount(v.workflows)} workflows e ${metricCount(v.alembic)} migrações Alembic.`,
    movijEvolution: `${metricCount(m.commits)} commits, ${metricCount(m.workflows)} workflows, ${metricCount(m.sql_schema)} esquema e ${metricCount(m.sql_migrations)} ${m.sql_migrations === 1 ? 'migração' : 'migrações'} SQL.`,
    movijPdf: movij.documentation.pdf_docs ? ` Mais ${metricCount(movij.documentation.pdf_docs)} PDF(s) em docs/.` : '',
    vitrineResilience,
    movijResilience: controlSummary(movij.controls, movijResilience),
    vitrineControls: `Controles versionados: ${vitrineResilience}`,
    movijControls: `Controles versionados: ${controlSummary(movij.controls, [...movijResilience, 'calendar_feed'])}`,
    vitrineGaps: snapshots ? `${metricCount(withoutId)} envios sem identificador de produto e ${metricCount(missing)} datas sem snapshot no período (${metricCount(snapshots)} snapshots disponíveis).` : 'Não há snapshots para avaliar lacunas.',
    vitrineFailure: rate === null ? 'Taxa não mensurável: sem registros de envio ou falha.' : `${metricPercent.format(rate / 10000)} (${metricCount(failed)} falhas entre ${metricCount(sent + failed)} registros com status de envio ou falha).`,
    vitrineSha: vitrine.sha.slice(0, 7),
    movijSha: movij.sha.slice(0, 7)
  };
}

async function loadMetrics() {
  try {
    const response = await fetch('data/metrics.json');
    if (!response.ok) return;
    const data = await response.json();
    if (data.schema !== 1) return;
    const fields = { ...data, display: describeMetrics(data) };
    const updates = [...document.querySelectorAll('#metricas [data-metric]')].map(element => {
      const value = element.dataset.metric.split('.').reduce((node, key) => node[key], fields);
      const isDate = element instanceof HTMLTimeElement;
      if (isDate && (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value))) throw new TypeError('Data inválida');
      const label = isDate ? metricDate(value) : typeof value === 'string' ? value : metricCount(value);
      return { element, label, isoDate: isDate ? value : null };
    });
    updates.forEach(({ element, label, isoDate }) => {
      element.textContent = label;
      if (isoDate) element.dateTime = isoDate;
    });
  } catch {
    // O HTML mantém o último recorte completo quando o JSON não pode ser lido.
  }
}

loadMetrics();
