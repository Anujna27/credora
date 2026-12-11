const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const demoSources=[{title:'UPI Customer Help Guide',page:12,text:'“Where a UPI transaction is unsuccessful and the customer’s account has been debited, the amount should be credited back within one working day. If the reversal is not received, the customer may raise a complaint with the bank, providing the transaction reference number.”',score:.92,section:'UPI reversals',version:'Demo v1'},{title:'Failed Transaction Policy',page:4,text:'“Customers may report failed payment transactions through official bank support. Include transaction date, amount and reference number where available.”',score:.84,section:'Failed transactions',version:'Demo v1'}];
let lastQuestion='',lastContext=[],answerReady=false;
const goldenCases=[{question:'What should I do if my UPI payment failed but my account was debited?',source:'UPI Customer Help Guide · page 12'},{question:'How long should I wait for a failed UPI reversal?',source:'UPI Customer Help Guide · page 12'},{question:'What details should I include in a failed payment complaint?',source:'Failed Transaction Policy · page 4'}];
function notify(text){const el=$('#thanks');if(el){el.textContent=text;setTimeout(()=>el.textContent='',2600)}}
function setAnswerText(text) {
  const host = $('#answerBody');
  host.replaceChildren();
  for (const paragraph of String(text || '').split(/\r?\n(?:\r?\n)+/)) {
    if (!paragraph.trim()) continue;
    const element = document.createElement('p');
    element.textContent = paragraph;
    host.append(element);
  }
}
function renderSources(chunks) {
  const list = $('#sourceList');
  list.replaceChildren();
  chunks.forEach((chunk, index) => {
    const button = document.createElement('button');
    button.className = 'src';
    button.dataset.id = String(index);
    const title = document.createElement('strong');
    title.textContent = chunk.document_title || chunk.title || chunk.document_id || 'Source document';
    const meta = document.createElement('small');
    meta.textContent = (chunk.section || 'Banking policy') + ' · Page ' + (chunk.page ?? chunk.page_number ?? '—');
    button.append(title, meta);
    button.onclick = () => showSource(index);
    list.append(button);
  });
  const count = chunks.length;
  $('.source-count').textContent = count + (count === 1 ? ' source used' : ' sources used');
  $('#evidenceCount').textContent = count + (count === 1 ? ' supporting passage' : ' supporting passages');
  $('#copy').disabled = count === 0;
}
function updateInspector(chunks){if(!Array.isArray(chunks))return;lastContext=chunks;renderSources(chunks);const host=$('#retrievalRows');host.replaceChildren();if(!chunks.length){const empty=document.createElement('div');empty.className='retrieval-row';empty.textContent='No supporting passages returned for this answer.';host.append(empty);$('#doc').textContent='No source selected';$('#page').textContent='PAGE —';$('#quote').textContent='The answer service did not return cited source text.';return}chunks.forEach((c,i)=>{const row=document.createElement('div');row.className='retrieval-row';const id=document.createElement('b'),info=document.createElement('span'),score=document.createElement('i');id.textContent=c.chunk_id||('Chunk '+String(i+1).padStart(2,'0'));info.textContent=(c.document_title||c.title||c.document_id||'Source document')+' · page '+(c.page??c.page_number??'—')+(c.section?' · '+c.section:'');const n=Number(c.retrieval_score??c.score);score.textContent=Number.isFinite(n)?n.toFixed(2):'—';row.title='Version: '+(c.document_version||c.version||'unspecified')+' · Access: '+(c.access_classification||c.access_level||'unspecified');row.append(id,info,score);host.append(row)});const details=$('#sources .inspector');if(details)details.open=true;showSource(0)}
function showSource(index){const c=lastContext[index];if(!c)return;$('#doc').textContent=c.document_title||c.title||c.document_id||'Source document';$('#page').textContent='PAGE '+(c.page??c.page_number??'—');$('#quote').textContent=c.text||c.passage||'No exact passage was returned for this source.';$$('.src[data-id]').forEach((x,i)=>x.classList.toggle('selected',i===index))}
let sourceTrigger;
function showSources(event) {
  sourceTrigger = event.currentTarget;
  $('#sources').classList.add('open');
  $('#mobileSources').setAttribute('aria-expanded', 'true');
  if (window.matchMedia('(max-width: 960px)').matches) {
    $('#closeSources').focus();
  } else {
    $('#sources').focus();
  }
}
function closeSources() {
  if (!$('#sources').classList.contains('open')) return;
  $('#sources').classList.remove('open');
  $('#mobileSources').setAttribute('aria-expanded', 'false');
  sourceTrigger?.focus();
}
$('#view').onclick = $('#nav').onclick = $('#mobileSources').onclick = showSources;
$('#closeSources').onclick = closeSources;
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !$('dialog[open]')) closeSources();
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
  const record = {
    rating: button.dataset.rating,
    question: lastQuestion,
    retrieved_context: lastContext,
    created_at: new Date().toISOString(),
  };
  try {
    const response = await window.credoraApiFetch('/api/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(record),
    });
    if (!response.ok) throw new Error('Feedback unavailable');
    notify('Feedback saved');
  } catch {
    notify('Feedback could not be saved');
  }
});
$('#mobileNew').onclick = () => $('#newChat').click();
$('#newChat').addEventListener('click', () => {
  sessionStorage.removeItem('credora_conversation_id');
  updateInspector([]);
  $('#evidenceStatus').textContent = 'Waiting for a question';
});
$('#ask').addEventListener('submit', async () => {
  // Read the input before the existing submit handler clears it.
  if (!$('#q').value.trim()) return;
  updateInspector([]);
  $('#evidenceStatus').textContent = 'Searching';
}, { capture: true });
new MutationObserver(() => {
  $('#evidenceStatus').textContent = $('.badge').textContent;
}).observe($('.badge'), { childList: true });

const sampleChunks = demoSources.map((source, index) => ({
  chunk_id: 'demo-' + (index + 1),
  document_title: source.title,
  page: source.page,
  section: source.section,
  version: source.version,
  access_classification: 'Customer',
  retrieval_score: source.score,
  text: source.text,
}));
lastQuestion = $('#userQuestion p').textContent;
updateInspector(sampleChunks);
$('#sources .inspector').open = false;
answerReady = true;
