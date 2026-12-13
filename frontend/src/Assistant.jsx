import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from './api';
import { SourceList } from './Evidence';

const suggestions = {
  draft: ['지원 직무와 관련된 문제 해결 경험을 바탕으로 지원 동기와 강점을 작성해줘', '성능 병목을 분석하고 개선한 경험을 700자 이내로 정리해줘', '협업 과정에서 맡은 역할과 기여를 중심으로 자소서 초안을 작성해줘'],
  qa: ['내 경험 중 백엔드 성능 개선 사례를 찾아줘', '시선이음에서 내가 구현한 내용을 정리해줘', '내비게이터에서 보안을 개선한 경험이 있나요?'],
};

function References({ references = [] }) {
  if (!references.length) return null;
  return <div className="chat-references"><h3>참고한 경험 <span>{references.length}</span></h3>{references.map((reference) => <article className="reference-card" key={reference.post_id}>
    {reference.project && <span className="project-badge">{reference.project}</span>}
    <h4><Link to={`/posts/${reference.post_id}`}>{reference.title}<span aria-hidden="true"> ↗</span></Link></h4>
    {reference.excerpt && <p className="reference-excerpt">{reference.excerpt}</p>}
    {reference.evidence_status && <p className="reference-status">{reference.evidence_status}</p>}
    <SourceList sources={reference.sources} />
    {!!reference.cautions?.length && <ul className="reference-cautions">{reference.cautions.map((caution, index) => <li key={index}>{caution}</li>)}</ul>}
  </article>)}</div>;
}

export default function Assistant() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');
  const [purpose, setPurpose] = useState('draft');
  const [companyInfo, setCompanyInfo] = useState('');
  const [jobRole, setJobRole] = useState('백엔드 개발자');
  const [contextChanged, setContextChanged] = useState(false);
  const requestRef = useRef(null);
  const bottomRef = useRef(null);

  useEffect(() => () => {
    requestRef.current?.abort();
    requestRef.current = null;
  }, []);

  useEffect(() => {
    if (messages.length || pending) bottomRef.current?.scrollIntoView({ block: 'nearest' });
  }, [messages, pending]);

  async function send(event) {
    event?.preventDefault();
    const question = input.trim();
    if (!question || requestRef.current) return;
    if (purpose === 'draft' && (!companyInfo.trim() || !jobRole.trim())) {
      setError('자소서 초안을 만들려면 기업정보와 지원 직무를 먼저 입력해 주세요.');
      document.getElementById(!companyInfo.trim() ? 'company-info' : 'job-role')?.focus();
      return;
    }
    const controller = new AbortController();
    requestRef.current = controller;
    const timer = setTimeout(() => controller.abort(), 90000);
    // 최근의 완성된 질문·답변 쌍만 전송하고 브라우저에는 전체 대화를 표시합니다.
    const history = messages.slice(-20).map(({ role, content }) => ({ role, content }));
    setError(''); setContextChanged(false); setPending(question); setInput('');
    try {
      const result = await api('/ai/chat', {
        method: 'POST', signal: controller.signal,
        body: JSON.stringify({ question, history, purpose, company_info: companyInfo.trim(), job_role: jobRole.trim() }),
      });
      if (requestRef.current !== controller) return;
      setMessages((previous) => [...previous,
        { role: 'user', content: question },
        { role: 'assistant', content: result.answer, model: result.model,
          references: result.references || [], insufficientEvidence: result.insufficient_evidence,
          followUpQuestions: result.follow_up_questions || [] },
      ]);
    } catch (error) {
      if (requestRef.current !== controller) return;
      setInput(question);
      setError(error.name === 'AbortError' ? '응답 시간이 초과됐어요. 잠시 후 다시 보내주세요.' : error.message);
    } finally {
      clearTimeout(timer);
      if (requestRef.current === controller) {
        requestRef.current = null;
        setPending('');
      }
    }
  }

  function reset() {
    if (requestRef.current) return;
    setMessages([]); setInput(''); setError(''); setContextChanged(false);
  }

  function changeContext(setter, value) {
    if (requestRef.current) return;
    if (messages.length) setContextChanged(true);
    setMessages([]); setError(''); setter(value);
  }

  return <section className="chat-page">
    <div className="chat-heading"><div><span className="eyebrow muted">YOUR EXPERIENCE, YOUR STORY</span><h1>내 경험으로 쓰는 자소서.</h1><p>기업과 문항에 맞는 경험을 찾고, 근거가 있는 문장으로 정리해요.</p></div>
      <button className="button secondary small" onClick={reset} disabled={!!pending || !messages.length}>새 대화</button>
    </div>
    <div className="career-tabs" role="group" aria-label="도우미 작업 선택"><button type="button" aria-pressed={purpose === 'draft'} onClick={() => { if (purpose !== 'draft') changeContext(setPurpose, 'draft'); }} disabled={!!pending}>자소서 초안</button><button type="button" aria-pressed={purpose === 'qa'} onClick={() => { if (purpose !== 'qa') changeContext(setPurpose, 'qa'); }} disabled={!!pending}>내 경험 질문</button></div>
    <section className="career-context panel" aria-label="지원 정보"><div className="career-context-heading"><h2>{purpose === 'draft' ? '어떤 기회를 준비하고 있나요?' : '어떤 관점에서 경험을 찾을까요?'}</h2><span>지원 정보를 바꾸면 이전 대화가 초기화됩니다.</span></div>
      <label htmlFor="job-role">지원 직무 {purpose === 'draft' && <span>*</span>}</label><input id="job-role" value={jobRole} onChange={(event) => changeContext(setJobRole, event.target.value)} placeholder="예: Java · Spring 백엔드 개발자" maxLength={200} disabled={!!pending} />
      <label htmlFor="company-info">기업정보 · 채용공고 {purpose === 'draft' ? <span>*</span> : <small>선택</small>}</label><textarea id="company-info" value={companyInfo} onChange={(event) => changeContext(setCompanyInfo, event.target.value)} placeholder="기업 소개, 담당 업무, 요구 역량 등 공고 내용을 붙여 넣어주세요." maxLength={10000} rows={4} disabled={!!pending} /><div className="career-context-help"><span>기업정보는 직접 입력한 내용을 사용합니다. 회사의 사실이나 내 성과를 임의로 추가하지 않아요.</span><span>{companyInfo.length.toLocaleString()} / 10,000</span></div>
    </section>
    <div className="chat-mode"><span>내 경험 기반 RAG</span>경험 기록을 검색해 출처와 함께 정리합니다. 자료가 부족하거나 개인 기여가 불명확하면 먼저 확인할 내용을 안내해요.</div>
    {contextChanged && <p className="context-change-notice" role="status">지원 정보가 바뀌어 이전 대화를 초기화했어요.</p>}
    <div className="chat-panel panel">
      <div className="chat-messages" role="log" aria-label="경험 도우미 대화 기록" aria-live="polite" aria-relevant="additions">
        {!messages.length && !pending && <div className="chat-welcome"><span className="chat-welcome-icon">✳</span><h2>{purpose === 'draft' ? '어떤 문항에 답하고 싶나요?' : '나를 설명할 경험을 찾아봐요.'}</h2><p>{purpose === 'draft' ? '위에 지원 정보를 입력하고, 자소서 문항을 보내주세요.' : '프로젝트, 역할, 문제 해결 과정을 물어보세요.'}</p><div className="chat-suggestions">{suggestions[purpose].map((question) => <button key={question} onClick={() => setInput(question)}>{question}<span aria-hidden="true">↗</span></button>)}</div></div>}
        {messages.map((message, index) => <article className={`chat-message ${message.role}`} key={index}><span className="chat-speaker">{message.role === 'user' ? '나' : '경험 도우미'}</span>{message.insufficientEvidence && <div className="insufficient-notice">답변에 필요한 근거가 충분하지 않아요.</div>}<div className="chat-bubble">{message.content}</div>{!!message.followUpQuestions?.length && <div className="follow-up-panel"><h3>더 확인하면 좋은 내용</h3><ul>{message.followUpQuestions.map((question, questionIndex) => <li key={questionIndex}>{question}</li>)}</ul></div>}<References references={message.references} />{message.model && <small className="chat-model">{message.model}</small>}</article>)}
        {pending && <><article className="chat-message user"><span className="chat-speaker">나</span><div className="chat-bubble">{pending}</div></article><div className="chat-pending" role="status"><span className="loading-dot" />관련 경험을 찾아 내용을 정리하고 있어요…</div></>}
        <div ref={bottomRef} />
      </div>
      {error && <div className="error" role="alert">{error}</div>}
      <form className="chat-form" onSubmit={send}>
        <label htmlFor="ai-question">{purpose === 'draft' ? '자소서 문항 · 추가 요청' : '내 경험에 대해 질문하기'}</label>
        <div className="chat-input-row"><textarea id="ai-question" value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => {
          // 한글 입력을 확정하는 Enter는 전송으로 처리하지 않습니다.
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.keyCode !== 229) {
            event.preventDefault(); send();
          }
        }} placeholder={purpose === 'draft' ? '지원 직무와 관련해 문제를 해결했던 경험을 작성해주세요. (Shift+Enter 줄바꿈)' : '내 경험에서 궁금한 내용을 입력하세요. (Shift+Enter 줄바꿈)'} rows={3} maxLength={4000} disabled={!!pending} required /><button className="button" type="submit" disabled={!!pending || !input.trim()}>{pending ? '정리 중…' : purpose === 'draft' ? '초안 만들기' : '경험 찾기'}</button></div>
        <div className="chat-input-help"><span>최종 제출 전 역할·수치·출처를 확인해 주세요. 화면을 떠나거나 새로고침하면 대화가 초기화됩니다.</span><span>{input.length.toLocaleString()} / 4,000</span></div>
      </form>
    </div>
  </section>;
}
