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

function initProjectFilters(filters) {
  const buttons = [...filters.querySelectorAll('button[data-filter]')];
  const cases = [...document.querySelectorAll('.case[data-categories], .other-projects li[data-categories]')];
  const otherProjects = document.querySelector('.other-projects');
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
    otherProjects.hidden = !otherProjects.querySelector('li:not([hidden])');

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
}

const projectFilters = document.querySelector('.filters');
if (projectFilters) initProjectFilters(projectFilters);
