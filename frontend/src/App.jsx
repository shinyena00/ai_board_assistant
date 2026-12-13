import { useEffect, useState } from 'react';
import { Link, NavLink, Route, Routes, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api } from './api';
import Assistant from './Assistant';
import { EvidenceBadge, EvidenceDetails } from './Evidence';

const dateFormat = new Intl.DateTimeFormat('ko-KR', {
  year: 'numeric', month: 'long', day: 'numeric', timeZone: 'Asia/Seoul',
});
const formatDate = (date) => dateFormat.format(new Date(date));

function Icon({ name, size = 20, ...props }) {
  const paths = {
    leaf: <><path d="M20 4C12 3 4 6 4 13a7 7 0 0 0 7 7c7 0 10-8 9-16Z" /><path d="m4 20 11-11M9 15v-4m0 4h4" /></>,
    search: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4.5 4.5" /></>,
    plus: <path d="M12 5v14M5 12h14" />,
    arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
    back: <path d="M19 12H5m6-6-6 6 6 6" />,
    chat: <path d="M20 11.5a8 8 0 0 1-8 8H5l-3 2v-10a9 9 0 0 1 18 0Z" />,
    spark: <><path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3Z" /><path d="M21 2v4m-2-2h4" /></>,
    book: <><path d="M12 5v16M3 4c4-1 6 0 9 2 3-2 5-3 9-2v15c-4-1-6 0-9 2-3-2-5-3-9-2V4Z" /></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name]}</svg>;
}

function Tags({ tags }) {
  return <div className="tags">{tags.map((tag) => <span className="tag" key={tag}>#{tag}</span>)}</div>;
}

function ErrorMessage({ message }) {
  return message ? <div className="error" role="alert">{message}</div> : null;
}

function Loading() {
  return <div className="empty" role="status"><span className="loading-dot" />경험 기록을 불러오고 있어요.</div>;
}

function Header() {
  return <header className="header"><div className="header-inner">
    <Link className="brand" to="/"><span className="brand-mark"><Icon name="leaf" size={24} /></span>경험이음<span className="brand-label">EXPERIENCE TO STORY</span></Link>
    <nav aria-label="주 메뉴"><NavLink to="/" end>내 경험</NavLink><NavLink to="/assistant"><Icon name="spark" size={17} />자소서 도우미</NavLink></nav>
    <Link className="button small header-write" to="/posts/new"><Icon name="plus" size={17} />경험 기록</Link>
  </div></header>;
}

function Home() {
  const [params, setParams] = useSearchParams();
  const q = params.get('q') || '';
  const page = Math.max(1, Number(params.get('page')) || 1);
  const [input, setInput] = useState(q);
  const [data, setData] = useState(null);
  const [stats, setStats] = useState(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => setInput(q), [q]);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError('');
    api(`/posts?q=${encodeURIComponent(q)}&page=${page}&page_size=9`, { signal: controller.signal })
      .then(setData).catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    api('/stats', { signal: controller.signal })
      .then(setStats).catch(() => {});
    return () => controller.abort();
  }, [q, page, retry]);

  function search(event) {
    event.preventDefault();
    setParams(input.trim() ? { q: input.trim() } : {});
  }
  function changePage(next) {
    setParams({ ...(q ? { q } : {}), page: String(next) });
    document.getElementById('board-heading')?.scrollIntoView({ behavior: 'smooth' });
  }
  const pages = data ? Math.ceil(data.total / data.page_size) : 0;

  return <>
    <section className="hero">
      <div className="hero-copy"><span className="eyebrow"><span />유재성의 경험을 연결하는 공간</span>
        <h1>기록한 경험이,<br /><em>나를 설명하는 문장으로.</em></h1>
        <p>프로젝트와 문제 해결의 순간을 차곡차곡.<br />내가 남긴 근거로, 지원하는 기회에 맞는 이야기를 만들어요.</p>
        <Link to="/assistant" className="button">내 경험으로 초안 만들기<Icon name="arrow" size={18} /></Link>
      </div>
      <div className="hero-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="art-label">YOUR EXPERIENCE,<br />YOUR NEXT CHAPTER.</div>
        <div className="art-note note-one"><span className="note-icon"><Icon name="chat" size={25} /></span><div>어떤 문제를 해결했나요?<small>직접 한 일과 확인된 결과를 기록해요.</small></div><span className="note-dot" /></div>
        <div className="art-note note-two"><span className="note-icon light"><Icon name="leaf" size={25} /></span><div>경험에 맞는 문장을 찾아요.<small>근거를 남기고, 나의 기여를 분명하게.</small></div></div>
        <div className="art-spark">✳</div><div className="art-caption">작은 기록이 만드는 다음 기회 ↗</div>
      </div>
    </section>
    <div className="board-layout"><section className="board">
      <div className="section-heading"><div><span className="eyebrow muted">MY EXPERIENCE LIBRARY</span><h2 id="board-heading">내 경험 모아보기 <span>{data?.total ?? '—'}</span></h2></div><span className="sort-label">최신순 ↓</span></div>
      <form className="search-form" onSubmit={search} role="search"><Icon name="search" /><input aria-label="제목과 본문 검색" placeholder="프로젝트, 기술, 해결했던 문제로 경험을 찾아보세요." value={input} onChange={(e) => setInput(e.target.value)} maxLength={200} /><button type="submit">검색</button></form>
      <div className="filter-row"><span className="filter-active">전체 경험</span><span>직접 한 일, 근거, 확인할 내용을 함께 남겨요.</span>{q && <button className="text-button" onClick={() => setParams({})}>검색 초기화 ×</button>}</div>
      {error ? <><ErrorMessage message={error} /><button className="button secondary" onClick={() => setRetry((value) => value + 1)}>다시 불러오기</button></> : !data ? <Loading /> : data.items.length === 0 ? <div className="empty"><Icon name="search" size={30} /><h3>{q ? '검색 결과가 없어요.' : '아직 경험 기록이 없어요.'}</h3><p>{q ? '다른 검색어로 찾아보세요.' : '나를 보여줄 첫 경험을 기록해 보세요.'}</p><Link to="/posts/new" className="button secondary">경험 기록하기</Link></div> : <>
        <div className="post-list">{data.items.map((post) => <article className="post-card" key={post.id}><div className="post-card-main"><EvidenceBadge evidence={post.evidence} /><Tags tags={post.tags} /><h3><Link to={`/posts/${post.id}`}>{post.title}</Link></h3><p className="excerpt">{post.body}</p><div className="post-meta"><span className="avatar">{post.author[0]}</span><span className="author">{post.author}</span><span className="meta-dot">·</span><time dateTime={post.created_at}>{formatDate(post.created_at)}</time></div></div><div className="comment-badge"><Icon name="chat" size={18} /><span>{post.comment_count}</span><small>댓글</small></div></article>)}</div>
        {pages > 1 && <nav className="pagination" aria-label="페이지 이동"><button disabled={page <= 1} onClick={() => changePage(page - 1)}>← 이전</button><span>{page} / {pages}</span><button disabled={page >= pages} onClick={() => changePage(page + 1)}>다음 →</button></nav>}
      </>}
    </section><aside>
      <div className="side-card ai-card"><span className="side-icon"><Icon name="spark" size={24} /></span><span className="eyebrow">FROM EXPERIENCE TO STORY</span><h3>나의 기록에서<br />답을 찾아요.</h3><p>지원하는 기업과 문항을 입력하면<br />관련 경험과 출처를 함께 정리해요.</p><Link className="side-link" to="/assistant">자소서 초안 만들기<Icon name="arrow" size={17} /></Link><span className="coming-label">내 경험 기반 RAG</span></div>
      <div className="side-card stats-card"><h3><Icon name="book" size={18} />차곡차곡 쌓인 경험</h3><div className="stat-row"><span>기록한 경험</span><strong>{stats?.posts ?? '—'}<small>개</small></strong></div><div className="stat-row"><span>보완한 생각</span><strong>{stats?.comments ?? '—'}<small>개</small></strong></div><p>경험을 남기고, 근거를 더하고, 다음 기회로.</p></div>
      <div className="guideline"><span>✳</span><p>나의 역할과 팀의 성과를 구분하고,<br />확인된 사실로 나를 설명해요.</p></div>
    </aside></div>
  </>;
}

function NewPost() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ title: '', body: '', author: '유재성', tags: '' });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const change = (event) => setForm({ ...form, [event.target.name]: event.target.value });

  async function submit(event) {
    event.preventDefault();
    if (saving) return;
    const tags = [...new Set(form.tags.split(',').map((tag) => tag.trim()).filter(Boolean))];
    if (!form.title.trim() || !form.body.trim() || !form.author.trim()) {
      setError('제목, 본문, 작성자를 공백 없이 입력해 주세요.'); return;
    }
    if (tags.length > 10 || tags.some((tag) => tag.length > 30)) {
      setError('태그는 최대 10개, 각 30자까지 입력할 수 있어요.'); return;
    }
    setSaving(true); setError('');
    try {
      const post = await api('/posts', { method: 'POST', body: JSON.stringify({ ...form, tags }) });
      navigate(`/posts/${post.id}`);
    } catch (error) { setError(error.message); }
    finally { setSaving(false); }
  }

  return <div className="reading-width"><Link to="/" className="back-link"><Icon name="back" size={17} />내 경험으로</Link><div className="page-intro"><span className="eyebrow muted">RECORD YOUR EXPERIENCE</span><h1>어떤 경험을 기록할까요?</h1><p>문제, 내 역할과 행동, 실제 결과를 근거와 함께 남겨주세요.</p></div>
    <form className="editor panel" onSubmit={submit}>
      <label htmlFor="title">제목 <span>*</span></label><input id="title" name="title" value={form.title} onChange={change} maxLength={200} required placeholder="예: DB 조회 병목을 분석하고 동시성을 개선한 경험" />
      <div className="editor-row"><div><label htmlFor="author">작성자 <span>*</span></label><input id="author" name="author" value={form.author} onChange={change} maxLength={50} required placeholder="이름 또는 닉네임" /></div><div><label htmlFor="tags">태그 <small>쉼표로 구분 · 최대 10개</small></label><input id="tags" name="tags" value={form.tags} onChange={change} placeholder="Mini DBMS, C, 성능개선, 문제해결" /></div></div>
      <label htmlFor="body">본문 <span>*</span></label><textarea id="body" name="body" value={form.body} onChange={change} maxLength={20000} rows={15} required placeholder={'프로젝트와 기간:\n\n상황과 해결할 문제:\n\n내 역할과 직접 한 행동:\n\n실제 결과와 확인 방법:\n\n근거 링크·문서:\n\n팀의 기여와 추가로 확인할 내용:'} /><div className="character-count">{form.body.length.toLocaleString()} / 20,000</div>
      <div className="ai-placeholder"><div><Icon name="spark" /><span>비슷한 경험 확인부터 제목·태그 추천까지<small>AI 점검은 Agent 구현 후 사용할 수 있어요.</small></span></div><button type="button" className="button secondary" disabled>AI로 점검 · 준비 중</button></div>
      <ErrorMessage message={error} /><div className="form-actions"><Link to="/" className="button secondary">취소</Link><button className="button" disabled={saving}>{saving ? '저장 중…' : '경험 저장하기'}<Icon name="arrow" size={17} /></button></div>
    </form></div>;
}

function PostDetail() {
  const { id } = useParams();
  const [post, setPost] = useState(null);
  const [error, setError] = useState('');
  const [commentError, setCommentError] = useState('');
  const [form, setForm] = useState({ author: '유재성', body: '' });
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setPost(null); setError(''); setForm({ author: '유재성', body: '' }); setNotice(''); setCommentError('');
    api(`/posts/${id}`, { signal: controller.signal }).then(setPost)
      .catch((error) => { if (error.name !== 'AbortError') setError(error.message); });
    return () => controller.abort();
  }, [id]);

  async function submitComment(event) {
    event.preventDefault();
    if (saving) return;
    if (!form.author.trim() || !form.body.trim()) { setCommentError('작성자와 댓글 내용을 입력해 주세요.'); return; }
    setSaving(true); setCommentError(''); setNotice('');
    try {
      const comment = await api(`/posts/${id}/comments`, { method: 'POST', body: JSON.stringify(form) });
      setPost((previous) => ({ ...previous, comments: [...previous.comments, comment] }));
      setForm((previous) => ({ ...previous, body: '' }));
      setNotice('댓글을 등록했어요. 생각을 나눠주셔서 고마워요.');
    } catch (error) { setCommentError(error.message); }
    finally { setSaving(false); }
  }

  return <div className="reading-width"><Link to="/" className="back-link"><Icon name="back" size={17} />전체 경험으로</Link>{error ? <ErrorMessage message={error} /> : !post ? <Loading /> : <>
    <article className="panel detail-panel"><EvidenceBadge evidence={post.evidence} /><Tags tags={post.tags} /><h1>{post.title}</h1><div className="post-meta"><span className="avatar">{post.author[0]}</span><span className="author">{post.author}</span><span className="meta-dot">·</span><time dateTime={post.created_at}>{formatDate(post.created_at)}</time><span className="post-number">#{post.id}</span></div><div className="post-body">{post.body}</div><EvidenceDetails evidence={post.evidence} /><div className="summary-row"><span><Icon name="spark" size={18} />경험과 피드백, 핵심만 간단히</span><button className="button secondary small" disabled>AI 요약 · 준비 중</button></div></article>
    <section className="panel comments"><h2>경험을 보완하는 피드백 <span>{post.comments.length}</span></h2>{post.comments.length === 0 ? <p className="muted-text">추가로 기억나는 상황이나 근거를 댓글로 남겨주세요.</p> : <div className="comment-list">{post.comments.map((comment) => <article className="comment" key={comment.id}><div className="post-meta"><span className="avatar">{comment.author[0]}</span><strong>{comment.author}</strong><time dateTime={comment.created_at}>{formatDate(comment.created_at)}</time></div><p>{comment.body}</p></article>)}</div>}
      <form className="comment-form" onSubmit={submitComment}><h3>추가 사실과 피드백 남기기</h3><label htmlFor="comment-author">작성자</label><input id="comment-author" value={form.author} onChange={(e) => setForm({ ...form, author: e.target.value })} maxLength={50} placeholder="이름 또는 닉네임" required /><label htmlFor="comment-body">댓글</label><textarea id="comment-body" value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} rows={4} maxLength={20000} placeholder="담당 역할, 측정 조건, 결과와 관련해 확인한 내용을 추가해 주세요." required /><ErrorMessage message={commentError} /><p className="success-notice" role="status">{notice}</p><div className="form-actions"><button className="button" disabled={saving}>{saving ? '등록 중…' : '댓글 등록'}<Icon name="arrow" size={17} /></button></div></form>
    </section>
  </>}</div>;
}

export default function App() {
  return <><Header /><main className="container"><Routes><Route path="/" element={<Home />} /><Route path="/posts/new" element={<NewPost />} /><Route path="/posts/:id" element={<PostDetail />} /><Route path="/assistant" element={<Assistant />} /><Route path="*" element={<div className="empty"><h1>페이지를 찾을 수 없어요.</h1><Link className="button" to="/">내 경험으로</Link></div>} /></Routes></main><footer className="footer"><Link className="footer-brand" to="/"><Icon name="leaf" size={18} />경험이음</Link><span>경험을 기록하고, 근거로 나를 설명합니다.</span><small>YOUR EXPERIENCE, YOUR NEXT CHAPTER.</small></footer></>;
}
