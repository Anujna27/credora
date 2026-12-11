const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const sampleSources = [
  {
    title: 'UPI Customer Help Guide', page: 12, section: 'UPI reversals', score: 0.92,
    text: 'If a UPI transaction is unsuccessful and the account was debited, the amount should be credited back within one working day. If the reversal is not received, the customer may raise a complaint with the bank.'
  },
  {
    title: 'Failed Transaction Policy', page: 4, section: 'Failed transactions', score: 0.84,
    text: 'Customers may report failed payment transactions through official bank support. Include the transaction date, amount and reference number where available.'
  }
];
let currentSources = [];
let sourceTrigger;

function setAnswer(text) {
  const body = $('#answerBody');
  body.replaceChildren();
  String(text || '').split(/\r?\n(?:\r?\n)+/).filter(part => part.trim()).forEach(part => {
    const paragraph = document.createElement('p');
    paragraph.textContent = part;
    body.append(paragraph);
  });
}

function selectSource(index) {
  const source = currentSources[index];
  if (!source) return;
  $('#doc').textContent = source.document_title || source.title || 'Source document';
  $('#page').textContent = 'Page ' + (source.page ?? source.page_number ?? '—');
  $('#quote').textContent = source.text || source.passage || 'No passage was returned for this source.';
  $$('.src').forEach((button, i) => button.classList.toggle('selected', i === index));
}

function updateSources(sources) {
  currentSources = Array.isArray(sources) ? sources : [];
  const list = $('#sourceList');
  list.replaceChildren();
  currentSources.forEach((source, index) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'src';
    const title = document.createElement('strong');
    title.textContent = source.document_title || source.title || 'Source document';
    const detail = document.createElement('small');
    detail.textContent = (source.section || 'Banking policy') + ' · Page ' + (source.page ?? source.page_number ?? '—');
    button.append(title, detail);
    button.addEventListener('click', () => selectSource(index));
    list.append(button);
  });
  const count = currentSources.length;
  $('#evidenceCount').textContent = count + (count === 1 ? ' supporting passage' : ' supporting passages');
  $('.source-count').textContent = count + (count === 1 ? ' source' : ' sources');
  $('#copy').disabled = count === 0;
  if (count) selectSource(0);
  else {
    $('#doc').textContent = 'No source available';
    $('#page').textContent = 'Page —';
    $('#quote').textContent = 'This answer has not returned a supporting passage.';
  }
  const rows = $('#retrievalRows');
  rows.replaceChildren();
  currentSources.forEach((source, index) => {
    const row = document.createElement('div');
    row.className = 'retrieval-row';
    const title = document.createElement('span');
    title.textContent = (source.document_title || source.title || 'Source') + ' · Page ' + (source.page ?? source.page_number ?? '—');
    const score = document.createElement('i');
    const value = Number(source.retrieval_score ?? source.score);
    score.textContent = Number.isFinite(value) ? value.toFixed(2) : String(index + 1);
    row.append(title, score);
    rows.append(row);
  });
}

function openSources(event) {
  sourceTrigger = event.currentTarget;
  const panel = $('#sources');
  panel.classList.add('open');
  if (window.matchMedia('(max-width: 800px)').matches) $('#closeSources').focus();
  else panel.focus();
}

function closeSources() {
  $('#sources').classList.remove('open');
  sourceTrigger?.focus();
}

$('#view').addEventListener('click', openSources);
$('#closeSources').addEventListener('click', closeSources);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && $('#sources').classList.contains('open')) closeSources();
});

$('#copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText($('#doc').textContent + ', ' + $('#page').textContent + ': ' + $('#quote').textContent);
    $('#copy').textContent = 'Copied';
    setTimeout(() => $('#copy').textContent = 'Copy citation', 1600);
  } catch {
    $('#copy').textContent = 'Clipboard unavailable';
  }
});

$('#newChat').addEventListener('click', () => {
  try { sessionStorage.removeItem('credora_conversation_id'); } catch { /* Storage can be unavailable. */ }
  $('#userQuestion').hidden = true;
  $('.badge').textContent = 'Ready';
  setAnswer('Ask a question about a bank policy or service to see a cited answer here.');
  updateSources([]);
  $('#q').focus();
});

$('#ask').addEventListener('submit', async event => {
  event.preventDefault();
  const input = $('#q');
  const question = input.value.trim();
  if (!question) return;
  input.value = '';
  $('#userQuestion').hidden = false;
  $('#userQuestion').querySelector('p').textContent = question;
  $('.badge').textContent = 'Searching';
  const send = $('#ask button');
  send.disabled = true;
  setAnswer('Checking the available banking guidance…');
  updateSources([]);
  try {
    const response = await window.credoraApiFetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, conversation_id: sessionStorage.getItem('credora_conversation_id') || undefined, mode: 'customer' })
    });
    if (!response.ok) throw new Error('Answer service unavailable');
    const data = await response.json();
    if (data.conversation_id) sessionStorage.setItem('credora_conversation_id', data.conversation_id);
    setAnswer(data.answer || 'There is not enough supporting information in the available documents to answer that.');
    updateSources(data.chunks || data.retrieved_chunks || data.citations || []);
    $('.badge').textContent = data.evidence_status || data.state || 'Sources checked';
  } catch {
    $('.badge').textContent = 'Example only';
    setAnswer('The answer service is not connected yet. This page can show the sample response, but new questions need the Credora backend.');
  } finally {
    send.disabled = false;
  }
});

updateSources(sampleSources);
