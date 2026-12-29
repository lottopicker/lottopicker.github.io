var NAMES = ['First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth', 'Seventh'];
var COLORS = { bar: '#2f9150', mode: '#e0a100', ink: '#1c2421', grid: '#e8eeea' };
var REFRESH_MS = 15 * 60 * 1000;

var current = null;
var lastFetch = 0;

function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function parseDate(iso) {
    return new Date(iso + 'T00:00:00');
}

function formatDate(iso, withWeekday) {
    var options = { year: 'numeric', month: 'long', day: 'numeric' };
    if (withWeekday) options.weekday = 'long';
    return parseDate(iso).toLocaleDateString('en-CA', options);
}

function toIso(d) {
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' +
        String(d.getDate()).padStart(2, '0');
}

// Lotto Max is drawn every Tuesday and Friday at 10:30 p.m. Eastern time.
function isDrawDay(d) {
    return d.getDay() === 2 || d.getDay() === 5;
}

// The first draw day after the latest saved draw, and the next one from today.
function drawDays(lastDrawIso) {
    var today = new Date();
    today.setHours(0, 0, 0, 0);
    var pending = parseDate(lastDrawIso);
    do pending.setDate(pending.getDate() + 1); while (!isDrawDay(pending));
    var next = new Date(today);
    while (!isDrawDay(next)) next.setDate(next.getDate() + 1);
    return { pending: pending < today ? toIso(pending) : null, next: toIso(next), today: toIso(today) };
}

function ball(n, extra) {
    return el('span', 'ball' + (extra ? ' ' + extra : ''), String(n));
}

function renderBalls(container, numbers, bonus, size) {
    container.replaceChildren();
    numbers.forEach(function (n) { container.appendChild(ball(n, size)); });
    if (bonus !== null && bonus !== undefined) {
        container.appendChild(el('span', 'plus', 'Bonus'));
        container.appendChild(ball(bonus, 'bonus' + (size ? ' ' + size : '')));
    }
}

function renderLatest(data) {
    var latest = data.recent[0];
    document.getElementById('latest-meta').textContent =
        formatDate(latest.date, true) + ' · Draw #' + latest.draw;
    renderBalls(document.getElementById('latest-balls'), latest.numbers, latest.bonus);

    var days = drawDays(data.lastDraw);
    var nextText = days.next === days.today
        ? 'Next draw: tonight at 10:30 p.m. ET.'
        : 'Next draw: ' + formatDate(days.next, true) + ' at 10:30 p.m. ET.';
    if (days.pending) {
        nextText = 'Results for ' + formatDate(days.pending, true) + ' will be added shortly. ' + nextText;
    } else {
        nextText += ' New results are added a few hours after each draw.';
    }
    document.getElementById('next-draw').textContent = nextText;
}

function renderStats(data) {
    document.getElementById('summary').textContent =
        data.draws.toLocaleString() + ' draws, ' + formatDate(data.firstDraw) +
        ' to ' + formatDate(data.lastDraw);

    var tbody = document.querySelector('#stats tbody');
    tbody.replaceChildren();
    data.positions.forEach(function (p, i) {
        var row = el('tr');
        [NAMES[i], p.average.toFixed(2), String(p.median)].forEach(function (text) {
            row.appendChild(el('td', null, text));
        });
        var mode = el('td', null, p.mode.join(', '));
        mode.appendChild(el('small', null, p.modeCount + ' times'));
        row.appendChild(mode);
        tbody.appendChild(row);
    });
}

function tickValues(max) {
    var ticks = [1];
    for (var t = 5; t < max; t += 5) ticks.push(t);
    if (max - ticks[ticks.length - 1] < 3) ticks.pop();
    ticks.push(max);
    return ticks;
}

function baseLayout(data) {
    return {
        margin: { t: 10, r: 10, b: 40, l: 44 },
        bargap: 0.15,
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { family: 'system-ui, -apple-system, Segoe UI, Roboto, sans-serif', size: 12, color: COLORS.ink },
        xaxis: {
            title: { text: 'Number', standoff: 8 },
            range: [0.4, data.maxNumber + 0.6],
            tickvals: tickValues(data.maxNumber),
            fixedrange: true,
            showgrid: false
        },
        yaxis: {
            title: { text: 'Times drawn', standoff: 6 },
            rangemode: 'tozero',
            fixedrange: true,
            gridcolor: COLORS.grid
        },
        showlegend: false
    };
}

var PLOT_CONFIG = { responsive: true, displayModeBar: false };

function line(x, dash) {
    return {
        type: 'line', xref: 'x', yref: 'paper', x0: x, x1: x, y0: 0, y1: 1,
        line: { color: COLORS.ink, width: 2, dash: dash }
    };
}

function renderCharts(data) {
    var grid = document.getElementById('charts');
    grid.replaceChildren();

    data.positions.forEach(function (p, i) {
        var card = el('div', 'card chart-card');
        card.appendChild(el('h3', null, NAMES[i] + ' number'));
        card.appendChild(el('p', 'muted',
            'Average ' + p.average.toFixed(2) + ' · Median ' + p.median + ' · Mode ' + p.mode.join(', ')));
        var chart = el('div', 'chart');
        card.appendChild(chart);
        grid.appendChild(card);

        var trace = {
            type: 'bar',
            x: data.x,
            y: p.y,
            marker: {
                color: data.x.map(function (n) { return p.mode.indexOf(n) >= 0 ? COLORS.mode : COLORS.bar; })
            },
            hovertemplate: '%{x}: drawn %{y} times<extra></extra>'
        };
        var layout = baseLayout(data);
        layout.shapes = [line(p.average, 'solid'), line(p.median, 'dash')];
        Plotly.react(chart, [trace], layout, PLOT_CONFIG);
    });

    var top = Math.max.apply(null, data.overall);
    var overall = {
        type: 'bar',
        x: data.x,
        y: data.overall,
        marker: { color: data.x.map(function (n, i) { return data.overall[i] === top ? COLORS.mode : COLORS.bar; }) },
        hovertemplate: '%{x}: drawn %{y} times<extra></extra>'
    };
    Plotly.react('overall', [overall], baseLayout(data), PLOT_CONFIG);
}

function renderRecent(data) {
    var list = document.getElementById('recent');
    list.replaceChildren();
    data.recent.forEach(function (d) {
        var item = el('li');
        var date = el('div', 'date', formatDate(d.date));
        date.appendChild(el('small', null, 'Draw #' + d.draw));
        item.appendChild(date);
        var balls = el('div', 'balls');
        renderBalls(balls, d.numbers, d.bonus, 'small');
        item.appendChild(balls);
        list.appendChild(item);
    });
}

function setStatus(text, isError) {
    var status = document.getElementById('status');
    status.textContent = text;
    status.className = 'status' + (isError ? ' error' : '');
}

function render(data) {
    renderLatest(data);
    renderStats(data);
    renderCharts(data);
    renderRecent(data);
    var updated = new Date(data.updated);
    setStatus('Data last updated ' + updated.toLocaleString('en-CA', {
        dateStyle: 'medium', timeStyle: 'short'
    }).replace(/\.$/, '') + '.');
}

function load() {
    lastFetch = Date.now();
    return fetch('data.json', { cache: 'no-store' })
        .then(function (response) {
            if (!response.ok) throw new Error('HTTP ' + response.status);
            return response.json();
        })
        .then(function (data) {
            if (current && current.updated === data.updated) return;
            current = data;
            render(data);
        })
        .catch(function () {
            if (!current) setStatus('Could not load the draw data. Check your connection and try again.', true);
        });
}

load();
setInterval(load, REFRESH_MS);
document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible' && Date.now() - lastFetch > 5 * 60 * 1000) load();
});

// Installable web app.
if ('serviceWorker' in navigator && location.protocol !== 'file:') {
    window.addEventListener('load', function () {
        navigator.serviceWorker.register('sw.js').catch(function () {});
    });
}

var installPrompt = null;
var installButton = document.getElementById('install');
window.addEventListener('beforeinstallprompt', function (event) {
    event.preventDefault();
    installPrompt = event;
    installButton.hidden = false;
});
installButton.addEventListener('click', function () {
    if (!installPrompt) return;
    installPrompt.prompt();
    installPrompt.userChoice.finally(function () {
        installPrompt = null;
        installButton.hidden = true;
    });
});
window.addEventListener('appinstalled', function () { installButton.hidden = true; });
