// ====================================================================
// SCRIPT 3 — STUDENT REFERENCE-LABELLING APP (blind)
// savana — reference labelling app (Paper 1, Script 3) | study: {{STUDY}}
//
// Each student opens this script in the Earth Engine Code Editor, presses
// Run, picks their student number, and labels their assigned points.
// The map class is NEVER available to the app (it reads the BLIND asset).
//
// FOR EACH POINT (the yellow square = one 10 m map pixel):
//   1. Look at very-high-resolution imagery FOR THE POINT'S YEAR:
//      Esri Wayback (pick a release from that year) or Google Earth
//      (historical imagery). Links are in the panel.
//   2. Check the Sentinel-2 dry- and wet-season images of that year (layers).
//   3. Optional: the NDVI chart for that year.
//   4. Choose the class that covers MOST of the yellow square, a confidence,
//      and press "Save & next". Add a note if unsure.
//   5. Every ~20 points: press "Save my labels → asset" or "Export my labels → Drive" (or copy the CSV).
//      To continue later, paste your CSV into "Resume" and click Load.
// ====================================================================

var POINTS_ASSET = '{{POINTS_ASSET}}';
var N_STUDENTS   = {{N_LABELLERS}};
var LABELS_FOLDER = '{{LABELS_FOLDER}}';   // asset folder for 'Save to asset' (needs write access)
var CS_MIN       = 0.60;
var DRY = {startMonth: 12, endMonth: 3};    // 1 Dec (Y-1) – 1 Mar (Y)
var WET = {startMonth: 6,  endMonth: 10};   // 1 Jun – 1 Oct (Y)

// Class keys = the paper's own class descriptions (Table 1), written as
// things you can see in imagery. No cover thresholds.
var CLASSES = [
  {code: 1, name: 'Core Woodland',
   key: 'Dense woodland: tree crowns mostly touch and form a near-continuous canopy; ' +
        'little or no grass visible between trees; stays green in the dry season.'},
  {code: 2, name: 'Open Woodland / Tree Savanna',
   key: 'Trees clearly present but separated: individual crowns visible with continuous ' +
        'grass between them; grass browns or burns in the dry season, trees stay greener.'},
  {code: 3, name: 'Shrub-Transition Savanna',
   key: 'Mainly low shrubs, thicket or young regrowth: fine, dense texture without large ' +
        'tree crowns; often regrowth after fire, farming or clearing.'},
  {code: 4, name: 'Grassland Systems',
   key: 'Grass with very few or no trees or shrubs; turns brown or shows burn scars in the ' +
        'dry season; includes grassy rock (ironpan) outcrops.'},
  {code: 5, name: 'Riparian / Wetland Vegetation',
   key: 'Dense green vegetation following a stream or valley, or seasonally flooded ground; ' +
        'usually a narrow band along a drainage line.'},
  {code: 6, name: 'Anthropogenic Disturbance',
   key: 'Human use: crop fields, fallows with field outlines, settlements, roads/tracks, ' +
        'cleared or bare ground.'},
  {code: 0, name: 'Cannot decide / no usable image',
   key: 'Use only if no imagery of the year shows the point clearly. Explain in the note.'}
];
var CONF = ['High', 'Medium', 'Low'];

// ── Imagery helpers ────────────────────────────────────────────────
var CSP = ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED');
function s2(region, start, end) {
  return ee.ImageCollection('COPERNICUS/S2_HARMONIZED').filterBounds(region).filterDate(start, end)
    .linkCollection(CSP, ['cs'])
    .map(function(i) { return i.updateMask(i.select('cs').gte(CS_MIN)); });
}
function season(region, y, s) {
  var start = s.startMonth > s.endMonth ? ee.Date.fromYMD(y - 1, s.startMonth, 1) : ee.Date.fromYMD(y, s.startMonth, 1);
  return s2(region, start, ee.Date.fromYMD(y, s.endMonth, 1)).median();
}

// ── State ───────────────────────────────────────────────────────────
var ALL = [];          // all points (client-side)
var MINE = [];         // this student's points
var LABELS = {};       // point_id -> {code, conf, note, t}
var student = null, idx = 0, pickCode = null, pickConf = null;

// ── UI ──────────────────────────────────────────────────────────────
var panel = ui.Panel({style: {width: '450px', padding: '8px'}});
ui.root.insert(0, panel);
var S = {small: {fontSize: '11px', color: '#555', whiteSpace: 'pre-wrap'},
         head: {fontWeight: 'bold', fontSize: '13px', margin: '10px 0 2px 8px'}};

panel.add(ui.Label('{{STUDY}} reference labelling', {fontSize: '18px', fontWeight: 'bold'}));
panel.add(ui.Label('Label what you SEE in the imagery of the point\'s year. ' +
  'The yellow square is one 10 m pixel; choose the class covering most of it.', S.small));

var studentSel = ui.Select({
  items: Array.apply(null, Array(N_STUDENTS)).map(function(_, i) { return 'Student ' + (i + 1); }),
  placeholder: 'Choose your student number', onChange: function(v) { setStudent(+v.split(' ')[1]); }});
panel.add(studentSel);

var progress = ui.Label('', {fontWeight: 'bold', color: '#2f6b3a'});
var info = ui.Label('', {fontSize: '13px', whiteSpace: 'pre-wrap'});
var nav = ui.Panel([
  ui.Button('◀ Prev', function() { show(idx - 1); }),
  ui.Button('Next ▶', function() { show(idx + 1); }),
  ui.Button('Next unlabelled', nextUnlabelled)
], ui.Panel.Layout.flow('horizontal'));
panel.add(progress); panel.add(nav); panel.add(info);

panel.add(ui.Label('Very-high-resolution imagery for this point', S.head));
var links = ui.Panel([], ui.Panel.Layout.flow('horizontal', true));
panel.add(links);

panel.add(ui.Label('Class', S.head));
var keyLabel = ui.Label('', S.small);
var clsButtons = CLASSES.map(function(c) {
  return ui.Button({label: c.name, style: {margin: '2px', fontSize: '11px'},
    onClick: function() { pickCode = c.code; refreshButtons(); }});
});
panel.add(ui.Panel(clsButtons, ui.Panel.Layout.flow('horizontal', true)));
panel.add(keyLabel);

panel.add(ui.Label('Confidence', S.head));
var confButtons = CONF.map(function(c) {
  return ui.Button({label: c, style: {margin: '2px'}, onClick: function() { pickConf = c; refreshButtons(); }});
});
panel.add(ui.Panel(confButtons, ui.Panel.Layout.flow('horizontal')));
var note = ui.Textbox({placeholder: 'Note (image date used, why unsure…)', style: {width: '420px'}});
panel.add(note);
var msg = ui.Label('', {color: '#b00000', fontSize: '12px'});
panel.add(ui.Button({label: '💾 Save & next', style: {fontWeight: 'bold'}, onClick: saveAndNext}));
panel.add(msg);

var showChart = ui.Checkbox({label: 'Show NDVI chart for this year (slower)', value: false,
  onChange: function() { show(idx); }});
var chartBox = ui.Panel();
panel.add(showChart); panel.add(chartBox);

panel.add(ui.Label('Save your work', S.head));
var csvBox = ui.Textbox({placeholder: 'Your CSV appears here — copy it somewhere safe', style: {width: '420px'}});
panel.add(ui.Panel([
  ui.Button('Show CSV', function() { csvBox.setValue(toCSV()); }),
  ui.Button('Export my labels → Drive', exportDrive),
  ui.Button('Save my labels → asset', exportAsset)
], ui.Panel.Layout.flow('horizontal')));
panel.add(csvBox);
var resumeBox = ui.Textbox({placeholder: 'Resume: paste your saved CSV, then Load', style: {width: '420px'}});
panel.add(resumeBox);
panel.add(ui.Button('Load', function() { loadCSV(resumeBox.getValue()); }));

// ── Logic ───────────────────────────────────────────────────────────
ee.FeatureCollection(POINTS_ASSET).evaluate(function(fc, err) {
  if (err) { info.setValue('Could not read the points asset: ' + err); return; }
  ALL = fc.features.map(function(f) { return f.properties; });
  info.setValue(ALL.length + ' points loaded. Choose your student number above.');
});

function setStudent(n) {
  student = n;
  MINE = ALL.filter(function(p) { return p.labeller_1 === n || p.labeller_2 === n; })
            .sort(function(a, b) { return a.point_id < b.point_id ? -1 : 1; });
  show(0);
}

function show(i) {
  if (!MINE.length) return;
  idx = Math.max(0, Math.min(MINE.length - 1, i));
  var p = MINE[idx], L = LABELS[p.point_id];
  pickCode = L ? L.code : null; pickConf = L ? L.conf : null; note.setValue(L ? L.note : '');
  msg.setValue(''); refreshButtons(); updateProgress();
  info.setValue('Point ' + p.point_id + '   |   YEAR ' + p.year +
    '\nLat ' + p.lat.toFixed(6) + ', Lon ' + p.lon.toFixed(6) +
    (L ? '\nAlready labelled: ' + nameOf(L.code) + ' (' + L.conf + ')' : ''));

  var pt = ee.Geometry.Point([p.lon, p.lat]);
  var region = pt.buffer(3000);
  var dry = season(region, p.year, DRY), wet = season(region, p.year, WET);
  Map.layers().reset([
    ui.Map.Layer(dry, {bands: ['B4', 'B3', 'B2'], min: 300, max: 2500}, p.year + ' dry season (Dec–Feb) true colour', true),
    ui.Map.Layer(wet, {bands: ['B4', 'B3', 'B2'], min: 200, max: 2000}, p.year + ' wet season (Jun–Sep) true colour', false),
    ui.Map.Layer(dry, {bands: ['B8', 'B11', 'B4'], min: 300, max: 4000}, p.year + ' dry season false colour (vegetation = red)', false),
    ui.Map.Layer(ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(pt.buffer(50))]), 1, 1), {palette: ['00ffff']}, '50 m context circle', true),
    ui.Map.Layer(ee.Image().byte().paint(ee.FeatureCollection([ee.Feature(pt.buffer(5).bounds())]), 1, 2), {palette: ['ffff00']}, 'Pixel (10 m)', true)
  ]);
  Map.setCenter(p.lon, p.lat, 17);

  links.clear();
  links.add(ui.Label('Esri Wayback (choose a ' + p.year + ' release)', {margin: '2px 8px'},
    'https://livingatlas.arcgis.com/wayback/#mapCenter=' + p.lon + '%2C' + p.lat + '%2C18'));
  links.add(ui.Label('Google Earth (use historical imagery for ' + p.year + ')', {margin: '2px 8px'},
    'https://earth.google.com/web/@' + p.lat + ',' + p.lon + ',300a,400d,35y,0h,0t,0r'));
  links.add(ui.Label('Google Maps satellite', {margin: '2px 8px'},
    'https://www.google.com/maps/@' + p.lat + ',' + p.lon + ',180m/data=!3m1!1e3'));

  chartBox.clear();
  if (showChart.getValue()) {
    var col = s2(pt.buffer(20), ee.Date.fromYMD(p.year - 1, 10, 1), ee.Date.fromYMD(p.year + 1, 1, 1))
      .map(function(im) { return im.normalizedDifference(['B8', 'B4']).rename('NDVI')
        .copyProperties(im, ['system:time_start']); });
    chartBox.add(ui.Chart.image.series(col, pt, ee.Reducer.mean(), 10)
      .setOptions({title: 'NDVI, Oct ' + (p.year - 1) + ' – Dec ' + p.year, vAxis: {viewWindow: {min: 0, max: 1}},
                   lineWidth: 1, pointSize: 3, legend: {position: 'none'}}));
  }
}

function refreshButtons() {
  clsButtons.forEach(function(b, i) { b.style().set('color', CLASSES[i].code === pickCode ? 'red' : 'black'); });
  confButtons.forEach(function(b, i) { b.style().set('color', CONF[i] === pickConf ? 'red' : 'black'); });
  var c = CLASSES.filter(function(x) { return x.code === pickCode; })[0];
  keyLabel.setValue(c ? c.name + ': ' + c.key : 'Pick a class (the description appears here).');
}

function saveAndNext() {
  if (pickCode === null || pickConf === null) { msg.setValue('Choose a class AND a confidence first.'); return; }
  if (pickCode === 0 && !note.getValue()) { msg.setValue('Please explain in the note why you cannot decide.'); return; }
  LABELS[MINE[idx].point_id] = {code: pickCode, conf: pickConf,
    note: (note.getValue() || '').replace(/[,\n\r]/g, ';'), t: new Date().toISOString()};
  nextUnlabelled();
}

function nextUnlabelled() {
  for (var k = 1; k <= MINE.length; k++) {
    var j = (idx + k) % MINE.length;
    if (!LABELS[MINE[j].point_id]) { show(j); return; }
  }
  updateProgress(); msg.setValue('All your points are labelled. Export your labels now!');
}

function updateProgress() {
  var done = MINE.filter(function(p) { return LABELS[p.point_id]; }).length;
  progress.setValue('Student ' + student + ': ' + done + ' / ' + MINE.length + ' labelled');
}

function nameOf(code) { return CLASSES.filter(function(c) { return c.code === code; })[0].name; }

function toCSV() {
  var rows = ['point_id,year,lat,lon,student,ref_code,ref_class,confidence,note,timestamp'];
  MINE.forEach(function(p) {
    var L = LABELS[p.point_id]; if (!L) return;
    rows.push([p.point_id, p.year, p.lat, p.lon, student, L.code, nameOf(L.code), L.conf, L.note, L.t].join(','));
  });
  return rows.join('\n');
}

function myLabelFeatures() {
  return MINE.filter(function(p) { return LABELS[p.point_id]; }).map(function(p) {
    var L = LABELS[p.point_id];
    return ee.Feature(ee.Geometry.Point([p.lon, p.lat]), {point_id: p.point_id, year: p.year,
      student: student, ref_code: L.code, ref_class: nameOf(L.code), confidence: L.conf, note: L.note, timestamp: L.t});
  });
}

function exportAsset() {
  if (!LABELS_FOLDER) { msg.setValue('No asset folder set: use Export → Drive.'); return; }
  var stamp = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
  Export.table.toAsset({collection: ee.FeatureCollection(myLabelFeatures()),
    description: '{{STUDY}}_labels_student_' + student,
    assetId: LABELS_FOLDER + '/{{STUDY}}_labels_student_' + student + '_' + stamp});
  msg.setValue('Export task created: open the Tasks tab (top right) and press RUN. Your labels are then saved in ' +
    LABELS_FOLDER + ' (each save is a new table; the newest label of each point is used).');
}

function exportDrive() {
  var feats = MINE.filter(function(p) { return LABELS[p.point_id]; }).map(function(p) {
    var L = LABELS[p.point_id];
    return ee.Feature(ee.Geometry.Point([p.lon, p.lat]), {point_id: p.point_id, year: p.year,
      student: student, ref_code: L.code, ref_class: nameOf(L.code), confidence: L.conf, note: L.note, timestamp: L.t});
  });
  Export.table.toDrive({collection: ee.FeatureCollection(feats),
    description: '{{STUDY}}_labels_student_' + student, fileFormat: 'CSV'});
  msg.setValue('Export task created: open the Tasks tab (top right) and press RUN. ' +
    'Then send the CSV from your Google Drive to the supervisor.');
}

function loadCSV(text) {
  if (!text) return;
  var lines = text.trim().split('\n'), n = 0;
  lines.slice(1).forEach(function(line) {
    var c = line.split(',');
    if (c.length < 10) return;
    LABELS[c[0]] = {code: +c[5], conf: c[7], note: c[8], t: c[9]};
    if (!student) student = +c[4];
    n++;
  });
  if (student) { studentSel.setValue('Student ' + student, false); setStudent(student); }
  msg.setValue(n + ' labels restored.');
}

Map.setOptions('SATELLITE');