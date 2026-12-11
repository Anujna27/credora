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
$('#draft').onclick=()=>{$('#modal').showModal();fillDraft()};$('#close').onclick=()=>$('#modal').close();['date','ref','bank'].forEach(id=>$('#'+id).addEventListener('input',fillDraft));
function fillDraft() {
  const draft = $('#draftText');
  if (draft.dataset.edited === 'true') return;
  const date = $('#date').value || '[Add date]';
  const reference = $('#ref').value || '[Add reference number]';
  const bank = $('#bank').value || 'Customer Support';
  draft.value = [
    'Subject: Complaint regarding failed UPI transaction',
    '',
    'Dear ' + bank + ',',
    '',
    'My UPI transaction failed, although my account was debited. Please investigate and advise on the reversal.',
    '',
    'Amount: ₹2,000',
    'Date: ' + date,
    'Reference: ' + reference,
    '',
    'Please confirm receipt and share the resolution timeline.',
    '',
    'Regards,',
    '[Your name]',
  ].join('\n');
}
$('#draftText').addEventListener('input',()=>$('#draftText').dataset.edited='true');
$('#generateDraft').onclick=async()=>{const payload={action_type:'failed_transaction_dispute',question:lastQuestion,details:{amount:'₹2,000',date:$('#date').value||null,reference_number:$('#ref').value||null,bank:$('#bank').value||null},evidence:lastContext};try{const r=await window.credoraApiFetch('/api/actions/draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});if(!r.ok)throw Error();const d=await r.json();$('#draftText').value=d.draft_body||d.body||$('#draftText').value;$('#draftText').dataset.edited='false';$('#status').textContent='Draft prepared. Review before using.'}catch{fillDraft();$('#status').textContent='Sample draft prepared. Connect /api/actions/draft for generated drafts.'}};
$('#copyDraft').onclick=async()=>{try{await navigator.clipboard.writeText($('#draftText').value);$('#status').textContent='Copied. Review before sending.'}catch{$('#draftText').select();$('#status').textContent='Draft selected; press Ctrl+C to copy.'}};
$('#copy').onclick=async()=>{try{await navigator.clipboard.writeText($('#doc').textContent+' '+$('#page').textContent+': '+$('#quote').textContent);notify('Citation copied')}catch{notify('Clipboard unavailable')}};
$('#newChat').onclick=()=>{lastQuestion='';lastContext=[];answerReady=false;$('#userQuestion').hidden=true;setAnswerText('Start a new conversation by asking a question about your bank’s policies or services.');$('.badge').textContent='Ready for a question';const rows=$('#retrievalRows');rows.replaceChildren();$$('.src[data-id]').forEach(x=>x.remove());$('#doc').textContent='No source selected';$('#page').textContent='PAGE —';$('#quote').textContent='Ask a question to see the exact supporting passage.';const count=$('.source-count');if(count)count.textContent='No sources yet';$('#q').focus()};
function normalizeCitations(data){return (Array.isArray(data.citations)?data.citations:[]).map(c=>({...c,text:c.quoted_passage||'',page:c.page??c.page_start??null,document_version:c.document_version||null}));}
$('#ask').onsubmit=async event=>{event.preventDefault();const input=$('#q'),question=input.value.trim();if(!question)return;input.value='';const card=$('#userQuestion');card.hidden=false;card.querySelector('p').textContent=question;lastQuestion=question;answerReady=false;const answer=$('#answerBody'),submit=$('#ask button');submit.disabled=true;setAnswerText('Credora is checking the authorized banking guidance…');$('.badge').textContent='Searching';try{const response=await window.credoraApiFetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question,conversation_id:sessionStorage.getItem('credora_conversation_id')||undefined,answer_mode:'DETAILED'})});if(!response.ok)throw Error('Answer endpoint unavailable');const data=await response.json();if(data.conversation_id)sessionStorage.setItem('credora_conversation_id',data.conversation_id);setAnswerText(data.answer||'I could not find enough supporting evidence in the available documents.');const chunks=data.chunks||data.retrieved_chunks||normalizeCitations(data);updateInspector(chunks);const status=data.state||data.evidence_status||data.status||'Evidence reviewed';$('.badge').textContent=status;$('.badge').title='Evidence status returned by Credora answer service';answerReady=true;notify('Answer updated from connected service')}catch{$('.badge').textContent='Service unavailable';setAnswerText('Credora’s answer service is unavailable. No live policy answer was returned.');notify('Answer service unavailable')}finally{submit.disabled=false;$('#answer').scrollIntoView({behavior:'smooth',block:'nearest'})}};
const goldenQuestions=[{question:'What should I do if my UPI payment failed but my account was debited?',source:'UPI Customer Help Guide · page 12'},{question:'How long should I wait for a failed UPI reversal?',source:'UPI Customer Help Guide · page 12'},{question:'What details should I include in a failed payment complaint?',source:'Failed Transaction Policy · page 4'}];
function showEvaluation(){const list=$('#goldenList');list.replaceChildren();goldenQuestions.forEach((c,i)=>{const row=document.createElement('div');row.className='golden-item';const badge=document.createElement('i'),q=document.createElement('b'),src=document.createElement('small');badge.textContent='READY';q.textContent=(i+1)+'. '+c.question;src.textContent='Expected source: '+c.source;row.append(badge,q,src);list.append(row)});$('#evaluation').showModal()}
$('#evalOpen').onclick=$('#evalOpenPanel').onclick=showEvaluation;$('#evalClose').onclick=()=>$('#evaluation').close();
$('#runEval').onclick=async()=>{const button=$('#runEval');button.disabled=true;$('#evalRunStatus').textContent='Running…';let result;try{const r=await window.credoraApiFetch('/api/evaluate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cases:goldenQuestions})});if(r.ok)result=await r.json()}catch{}if(result){const cases=result.results||result.cases||[];$('#evalCount').textContent=cases.length||goldenQuestions.length;const value=result.citation_coverage??result.metrics?.citation_coverage;$('#evalCoverage').textContent=value==null?'—':Math.round(Number(value)>1?Number(value):Number(value)*100)+'%';$('#evalRunStatus').textContent='API results';$('#evalNote').textContent='Measured results returned by /api/evaluate.';[...$('#goldenList').children].forEach((el,i)=>{const c=cases[i]||{};el.querySelector('i').textContent=c.status||(c.passed?'PASS':'RESULT');el.querySelector('small').textContent=c.reason||c.source||goldenQuestions[i].source})}else{$('#evalCoverage').textContent='—';$('#evalRunStatus').textContent='Not connected';$('#evalNote').textContent='No measured score shown. Connect POST /api/evaluate to run these cases.'}button.disabled=false};
$$('[data-rating]').forEach(button => button.onclick = async () => {
  if (!answerReady) {
    notify('Ask a question first to rate the answer');
    return;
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
