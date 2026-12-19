var NAMES = ['First', 'Second', 'Third', 'Fourth', 'Fifth', 'Sixth', 'Seventh'];

function formatDate(iso) {
    return new Date(iso + 'T00:00:00').toLocaleDateString('en-CA', {
        year: 'numeric', month: 'long', day: 'numeric'
    });
}

document.getElementById('summary').textContent =
    LOTTO_DATA.draws.toLocaleString() + ' draws from ' + formatDate(LOTTO_DATA.firstDraw) +
    ' to ' + formatDate(LOTTO_DATA.lastDraw) + '.';

var tbody = document.querySelector('#stats tbody');

LOTTO_DATA.positions.forEach(function (p, i) {
    var row = document.createElement('tr');
    [NAMES[i] + ' Number', p.average.toFixed(2), p.median,
     p.mode.join(', ') + ' (' + p.modeCount + ' times)'].forEach(function (text) {
        var cell = document.createElement('td');
        cell.textContent = text;
        row.appendChild(cell);
    });
    tbody.appendChild(row);

    var data = [{ x: p.x, y: p.y, type: 'bar' }];
    var layout = {
        title: NAMES[i] + ' Number<br><sub>Average ' + p.average.toFixed(2) +
               ' · Median ' + p.median + ' · Mode ' + p.mode.join(', ') + '</sub>',
        xaxis: { title: 'Number' },
        yaxis: { title: '# of Occurrences' }
    };
    Plotly.newPlot('number' + (i + 1), data, layout);
});
