/* Zeigt den Stand des Servers an. Alle Regeln liegen in family_hub/hub.py. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var LABEL = { lunch: 'Mittag', dinner: 'Abend' }, FOOD = ['#e8703a', '#7fa53a', '#e9a13b', '#c9472f'];
  var view = null, day = null, meal = new Date().getHours() < 15 ? 'lunch' : 'dinner', options = [], last = '', touched = 0;

  function plate(on, i) {
    if (!on) return '<svg viewBox="0 0 200 150" aria-hidden="true"><circle cx="100" cy="76" r="59" fill="none" stroke="currentColor" stroke-width="3" stroke-dasharray="7 9" opacity=".5"/></svg>';
    return '<svg viewBox="0 0 200 150" aria-hidden="true"><ellipse cx="103" cy="84" rx="62" ry="61" opacity=".14"/><circle cx="100" cy="76" r="61" fill="#fff"/><circle cx="100" cy="76" r="45" fill="#f1e9ee"/><path d="M66 82c-2-24 18-40 38-37 24 2 36 22 30 40-7 21-62 23-68-3z" fill="' + FOOD[i % 4] + '"/><g fill="#5d8a2c"><circle cx="112" cy="84" r="6"/><circle cx="88" cy="88" r="5"/><circle cx="104" cy="66" r="4"/></g><g fill="none" stroke="#8d7c93" stroke-width="5" stroke-linecap="round"><path d="M20 56v64M12 34v14q0 8 8 8t8-8V34M20 34v18M180 72v48"/></g><path d="M178 34q12 6 10 40h-10z" fill="#8d7c93"/></svg>';
  }
  function shift(iso, days) {
    var p = iso.split('-'), d = new Date(Date.UTC(+p[0], p[1] - 1, +p[2] + days));
    return d.toISOString().slice(0, 10);
  }
  function events(d) {
    return d.events.map(function (e) { return esc((e.time ? e.time + ' ' : '') + e.title); });
  }
  function current() { return view.week.filter(function (d) { return d.date === view.date; })[0]; }

  function draw() {
    var d = current(), m = d.meals[meal], focus = document.activeElement && document.activeElement.id;
    var cooking = '';
    $('lunch').setAttribute('aria-pressed', meal === 'lunch'); $('dinner').setAttribute('aria-pressed', meal === 'dinner');
    $('undo').disabled = !view.can_undo;
    $('range').textContent = 'Woche vom ' + view.week[0].label + ' bis ' + view.week[6].label + (view.demo ? ' Beispieldaten' : '');
    $('table').innerHTML = m.people.map(function (p, i) {
      return '<button id="t-' + esc(p.id) + '" data-slot="' + m.slot + '" data-person="' + esc(p.id) + '" data-on="' + (p.present ? 1 : 0) + '" aria-pressed="' + p.present + '">' + plate(p.present, i) + '<b>' + esc(p.name) + '</b><span>' + (p.present ? (p.arrival !== null ? 'kommt ' + esc(p.note) : 'ist da') : (p.arrival !== null && !p.manual ? 'erst ' + esc(p.note) + ' daheim' : esc(p.note))) + '</span></button>';
    }).join('');
    if (m.count && m.dish) {
      cooking = '<div><p>' + (m.planned ? 'Geplant' : 'Vorschlag') + '</p><p class="dish">' + esc(m.dish.name) + '</p><p>Kochzeit ' + m.dish.minutes + ' Minuten, ihr habt ' + m.cook_minutes + '.</p></div>';
      if (!m.planned) cooking += '<div class="act"><button class="b main" data-do="accept">Übernehmen</button><button class="b" data-do="next">Anderer Vorschlag</button></div>';
    } else if (m.count) cooking = '<p>Kein freies Gericht passt zur Kochzeit.</p>';
    else cooking = '<p>Hier muss niemand kochen.</p>';
    if (m.reminder) {
      cooking += '<div class="note"><div><b>Erinnerung um ' + m.reminder.at + '</b><p>' + (m.reminder.started ? 'Es wird gekocht. ' : '') + 'Fertig um ' + m.reminder.ready + '.' + (m.reminder.late ? ' Das sind ' + m.reminder.late + ' Minuten zu spät.' : '') + '</p></div>' +
        (m.reminder.started ? '' : '<div class="act"><button class="b main" data-do="start">Ich fange an</button><button class="b" data-do="snooze">In 10 Minuten nochmal</button><button class="b" data-do="faster">Schnelleres Gericht</button></div>') + '</div>';
    }
    if (m.planned) cooking += '<div class="act"><button class="b" data-do="remove">Aus dem Plan nehmen</button></div>';
    $('day').innerHTML = '<h3>' + d.name + (meal === 'dinner' ? 'abend' : '') + ': ' + (m.count ? (m.count === 1 ? 'eine Person' : m.count + ' Personen') + ' um ' + m.time : 'niemand isst mit') + '</h3>' +
      (d.events.length ? '<p><b>' + events(d).join('<br>') + '</b></p>' : '') + cooking;
    $('wh').textContent = 'Die Woche: ' + LABEL[meal] + 'essen';
    $('week').style.setProperty('--n', m.people.length);
    $('week').innerHTML = '<div class="row names"><span></span>' + m.people.map(function (p) { return '<span>' + esc(p.name) + '</span>'; }).join('') + '<span class="m">Essen</span></div>' + view.week.map(function (w) {
      var x = w.meals[meal], other = meal === 'lunch' ? 'dinner' : 'lunch', o = w.meals[other];
      return '<div class="row' + (w.date === view.date ? ' sel' : '') + (w.date === view.today ? ' now' : '') + '"><button class="d" id="d-' + w.date + '" data-day="' + w.date + '" aria-label="' + w.name + ' anzeigen"><b>' + w.name.slice(0, 2) + '</b><small>' + w.label + '</small></button>' +
        x.people.map(function (p) { return '<button id="c-' + w.date + '-' + esc(p.id) + '" class="c' + (p.present ? ' in' : '') + (p.manual ? ' man' : '') + '" data-slot="' + x.slot + '" data-person="' + esc(p.id) + '" data-on="' + (p.present ? 1 : 0) + '" aria-pressed="' + p.present + '" aria-label="' + w.name + ', ' + esc(p.name) + ': ' + (p.present ? 'isst mit' : 'isst nicht mit') + '">' + (p.manual && !p.present ? 'weg' : esc(p.note)) + '</button>'; }).join('') +
        '<div class="m">' + (!x.count ? 'Niemand da' : x.planned ? '<b>' + esc(x.dish.name) + '</b>' : 'Noch offen') + (o.planned ? '<small>' + LABEL[other] + ': ' + esc(o.dish.name) + '</small>' : '') + events(w).map(function (e) { return '<small>' + e + '</small>'; }).join('') + '</div></div>';
    }).join('');
    $('ln').textContent = view.shopping.length ? 'Für alle geplanten Essen dieser Woche, passend zur Zahl der Esser.' : 'Plant ein Gericht, dann erscheinen hier die Zutaten.';
    $('list').innerHTML = view.shopping.map(function (r, i) { return '<li><label class="' + (r.done ? 'done' : '') + '"><input type="checkbox" id="g' + i + '" data-item="' + esc(r.item) + '"' + (r.done ? ' checked' : '') + '>' + esc(r.item) + '<output>' + esc(r.amount) + '</output></label></li>'; }).join('');
    $('src').textContent = view.sources.map(function (s) { return s.name + ': ' + (s.at ? 'Stand ' + new Date(s.at * 1000).toLocaleString('de-DE', { dateStyle: 'short', timeStyle: 'short' }) : 'noch keine Daten') + (s.ok ? '' : ', gerade nicht erreichbar'); }).join(' · ');
    if (focus && $(focus) && document.activeElement !== $(focus)) $(focus).focus({ preventScroll: true });
  }

  function load() {
    return fetch('/api/view?meal=' + meal + (day ? '&date=' + day : ''), { credentials: 'same-origin' }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.text();
    }).then(function (text) {
      $('warn').textContent = '';
      if (text === last) return;
      last = text; view = JSON.parse(text); draw();
    }).catch(function () { $('warn').textContent = 'Der Hub ist gerade nicht erreichbar. Ihr seht den letzten Stand.'; });
  }
  function say(result) {
    options = result.options || [];
    $('out').innerHTML = esc(result.message || '') + (options.length ? '<div class="act">' + options.map(function (o, i) { return '<button class="b" data-option="' + i + '">' + esc(o.label) + '</button>'; }).join('') + '</div>' : '');
  }
  function act(action) {
    return fetch('/api/action', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(action) }).then(function (r) { return r.json(); }).then(function (result) {
      say(result);
      if (result.slot) { day = result.slot.split('/')[0]; meal = result.slot.split('/')[1]; }
      last = '';
      return load();
    }).catch(function () { say({ message: 'Das hat nicht geklappt. Bitte noch einmal versuchen.' }); last = ''; return load(); });
  }
  document.addEventListener('click', function (e) {
    touched = Date.now();
    var b = e.target.closest('button');
    if (!b || !view || b.closest('form')) return;
    var data = b.dataset, slot = current().meals[meal].slot;
    if (data.option) return act(options[+data.option].action);
    if (data.person) { day = data.slot.split('/')[0]; return act({ type: 'presence', slot: data.slot, person: data.person, present: data.on !== '1' }); }
    if (data.do) return act({ type: data.do, slot: slot });
    if (b.id === 'undo') return act({ type: 'undo' });
    say({});
    if (data.day) day = data.day;
    else if (b.id === 'lunch' || b.id === 'dinner') meal = b.id;
    else if (b.id === 'prev') day = shift(view.date, -7);
    else if (b.id === 'following') day = shift(view.date, 7);
    else if (b.id === 'today') day = null;
    load();
  });
  $('cmd').addEventListener('submit', function (e) {
    e.preventDefault();
    var text = $('say').value.trim();
    if (!text || !view) return;
    act({ type: 'command', text: text, slot: current().meals[meal].slot }).then(function () { $('say').value = ''; });
  });
  $('list').addEventListener('change', function (e) { act({ type: 'bought', week: view.monday, item: e.target.dataset.item, done: e.target.checked }); });
  // Das Küchentablet springt nach zehn ruhigen Minuten zurück auf heute.
  setInterval(function () {
    if (Date.now() - touched > 600000) { day = null; meal = new Date().getHours() < 15 ? 'lunch' : 'dinner'; }
    load();
  }, 10000);
  touched = Date.now();
  load();
})();
