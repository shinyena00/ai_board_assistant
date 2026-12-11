import { useEffect, useState } from 'react';
import { Link, NavLink, Route, Routes, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api } from './api';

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
  return <div className="empty" role="status"><span className="loading-dot" />게시글을 불러오고 있어요.</div>;
}

function Header() {
  return <header className="header"><div className="header-inner">
    <Link className="brand" to="/"><span className="brand-mark"><Icon name="leaf" size={24} /></span>정글 보드<span className="brand-label">JUNGLE BOARD</span></Link>
    <nav aria-label="주 메뉴"><NavLink to="/" end>게시판</NavLink><NavLink to="/assistant"><Icon name="spark" size={17} />AI 도우미<span className="soon">SOON</span></NavLink></nav>
    <Link className="button small header-write" to="/posts/new"><Icon name="plus" size={17} />글 쓰기</Link>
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
      <div className="hero-copy"><span className="eyebrow"><span />함께 배우고, 함께 자라는 공간</span>
        <h1>혼자 고민한 질문,<br /><em>함께 찾는 답.</em></h1>
        <p>오늘의 막막함을 내일의 배움으로.<br />작은 질문부터 새로운 발견까지, 정글에서 나눠보세요.</p>
        <Link to="/posts/new" className="button">첫 질문 나누기<Icon name="arrow" size={18} /></Link>
      </div>
      <div className="hero-art" aria-hidden="true"><div className="orbit orbit-one" /><div className="orbit orbit-two" /><div className="art-label">A LITTLE QUESTION,<br />A NEW CONNECTION.</div>
        <div className="art-note note-one"><span className="note-icon"><Icon name="chat" size={25} /></span><div>이런 건 왜 그럴까요?<small>좋은 배움은 질문에서 시작하니까.</small></div><span className="note-dot" /></div>
        <div className="art-note note-two"><span className="note-icon light"><Icon name="leaf" size={25} /></span><div>같이 생각해 볼까요?<small>서로의 경험이 답이 되는 곳.</small></div></div>
        <div className="art-spark">✳</div><div className="art-caption">작은 질문이 만드는 큰 성장 ↗</div>
      </div>
    </section>
    <div className="board-layout"><section className="board">
      <div className="section-heading"><div><span className="eyebrow muted">OUR KNOWLEDGE GARDEN</span><h2 id="board-heading">이야기 모아보기 <span>{data?.total ?? '—'}</span></h2></div><span className="sort-label">최신순 ↓</span></div>
      <form className="search-form" onSubmit={search} role="search"><Icon name="search" /><input aria-label="제목과 본문 검색" placeholder="어떤 이야기가 궁금하세요? 제목이나 내용을 검색해 보세요." value={input} onChange={(e) => setInput(e.target.value)} maxLength={200} /><button type="submit">검색</button></form>
      <div className="filter-row"><span className="filter-active">전체 이야기</span><span>운영체제부터 AI까지, 배움을 기록해요.</span>{q && <button className="text-button" onClick={() => setParams({})}>검색 초기화 ×</button>}</div>
      {error ? <><ErrorMessage message={error} /><button className="button secondary" onClick={() => setRetry((value) => value + 1)}>다시 불러오기</button></> : !data ? <Loading /> : data.items.length === 0 ? <div className="empty"><Icon name="search" size={30} /><h3>{q ? '검색 결과가 없어요.' : '아직 이야기가 없어요.'}</h3><p>{q ? '다른 검색어로 찾아보세요.' : '첫 질문을 남기거나 seed 데이터를 추가해 보세요.'}</p><Link to="/posts/new" className="button secondary">질문 작성하기</Link></div> : <>
        <div className="post-list">{data.items.map((post) => <article className="post-card" key={post.id}><div className="post-card-main"><Tags tags={post.tags} /><h3><Link to={`/posts/${post.id}`}>{post.title}</Link></h3><p className="excerpt">{post.body}</p><div className="post-meta"><span className="avatar">{post.author[0]}</span><span className="author">{post.author}</span><span className="meta-dot">·</span><time dateTime={post.created_at}>{formatDate(post.created_at)}</time></div></div><div className="comment-badge"><Icon name="chat" size={18} /><span>{post.comment_count}</span><small>댓글</small></div></article>)}</div>
        {pages > 1 && <nav className="pagination" aria-label="페이지 이동"><button disabled={page <= 1} onClick={() => changePage(page - 1)}>← 이전</button><span>{page} / {pages}</span><button disabled={page >= pages} onClick={() => changePage(page + 1)}>다음 →</button></nav>}
      </>}
    </section><aside>
      <div className="side-card ai-card"><span className="side-icon"><Icon name="spark" size={24} /></span><span className="eyebrow">YOUR LEARNING PARTNER</span><h3>질문에 한 걸음<br />더 가까이.</h3><p>관련 글을 찾고, 생각을 정리하는<br />AI 도우미를 준비하고 있어요.</p><Link className="side-link" to="/assistant">AI 도우미 살펴보기<Icon name="arrow" size={17} /></Link><span className="coming-label">다음 단계에서 만나요</span></div>
      <div className="side-card stats-card"><h3><Icon name="book" size={18} />함께 쌓은 배움</h3><div className="stat-row"><span>나눈 이야기</span><strong>{stats?.posts ?? '—'}<small>개</small></strong></div><div className="stat-row"><span>주고받은 생각</span><strong>{stats?.comments ?? '—'}<small>개</small></strong></div><p>하나의 질문도, 누군가에겐 소중한 힌트.</p></div>
      <div className="guideline"><span>✳</span><p>모르는 걸 편하게 묻고,<br />아는 것을 다정하게 나눠요.</p></div>
    </aside></div>
  </>;
}

function NewPost() {
  const navigate = useNavigate();
  const [form, setForm] = useState({ title: '', body: '', author: '', tags: '' });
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

  return <div className="reading-width"><Link to="/" className="back-link"><Icon name="back" size={17} />게시판으로</Link><div className="page-intro"><span className="eyebrow muted">SHARE YOUR QUESTION</span><h1>어떤 생각을 나누고 싶나요?</h1><p>잘 정리되지 않은 질문도 괜찮아요. 함께 답을 찾아가요.</p></div>
    <form className="editor panel" onSubmit={submit}>
      <label htmlFor="title">제목 <span>*</span></label><input id="title" name="title" value={form.title} onChange={change} maxLength={200} required placeholder="궁금한 점이 드러나는 제목을 적어주세요." />
      <div className="editor-row"><div><label htmlFor="author">작성자 <span>*</span></label><input id="author" name="author" value={form.author} onChange={change} maxLength={50} required placeholder="어떻게 불러드릴까요?" /></div><div><label htmlFor="tags">태그 <small>쉼표로 구분 · 최대 10개</small></label><input id="tags" name="tags" value={form.tags} onChange={change} placeholder="운영체제, 스레드, 질문" /></div></div>
      <label htmlFor="body">본문 <span>*</span></label><textarea id="body" name="body" value={form.body} onChange={change} maxLength={20000} rows={13} required placeholder={'어떤 부분이 궁금한가요?\n시도해 본 방법이나 관련 상황을 함께 적으면 더 좋은 답을 받을 수 있어요.'} /><div className="character-count">{form.body.length.toLocaleString()} / 20,000</div>
      <div className="ai-placeholder"><div><Icon name="spark" /><span>비슷한 질문 확인부터 제목·태그 추천까지<small>AI 점검은 Agent 구현 후 사용할 수 있어요.</small></span></div><button type="button" className="button secondary" disabled>AI로 점검 · 준비 중</button></div>
      <ErrorMessage message={error} /><div className="form-actions"><Link to="/" className="button secondary">취소</Link><button className="button" disabled={saving}>{saving ? '저장 중…' : '게시글 올리기'}<Icon name="arrow" size={17} /></button></div>
    </form></div>;
}

function PostDetail() {
  const { id } = useParams();
  const [post, setPost] = useState(null);
  const [error, setError] = useState('');
  const [commentError, setCommentError] = useState('');
  const [form, setForm] = useState({ author: '', body: '' });
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setPost(null); setError(''); setForm({ author: '', body: '' }); setNotice(''); setCommentError('');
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

  return <div className="reading-width"><Link to="/" className="back-link"><Icon name="back" size={17} />전체 이야기로</Link>{error ? <ErrorMessage message={error} /> : !post ? <Loading /> : <>
    <article className="panel detail-panel"><Tags tags={post.tags} /><h1>{post.title}</h1><div className="post-meta"><span className="avatar">{post.author[0]}</span><span className="author">{post.author}</span><span className="meta-dot">·</span><time dateTime={post.created_at}>{formatDate(post.created_at)}</time><span className="post-number">#{post.id}</span></div><div className="post-body">{post.body}</div><div className="summary-row"><span><Icon name="spark" size={18} />긴 이야기, 핵심만 간단히</span><button className="button secondary small" disabled>AI 요약 · 준비 중</button></div></article>
    <section className="panel comments"><h2>함께 나눈 생각 <span>{post.comments.length}</span></h2>{post.comments.length === 0 ? <p className="muted-text">아직 댓글이 없어요. 첫 생각을 나눠주세요.</p> : <div className="comment-list">{post.comments.map((comment) => <article className="comment" key={comment.id}><div className="post-meta"><span className="avatar">{comment.author[0]}</span><strong>{comment.author}</strong><time dateTime={comment.created_at}>{formatDate(comment.created_at)}</time></div><p>{comment.body}</p></article>)}</div>}
      <form className="comment-form" onSubmit={submitComment}><h3>내 생각 보태기</h3><label htmlFor="comment-author">작성자</label><input id="comment-author" value={form.author} onChange={(e) => setForm({ ...form, author: e.target.value })} maxLength={50} placeholder="이름 또는 닉네임" required /><label htmlFor="comment-body">댓글</label><textarea id="comment-body" value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} rows={4} maxLength={20000} placeholder="도움이 되는 경험이나 새로운 생각을 나눠주세요." required /><ErrorMessage message={commentError} /><p className="success-notice" role="status">{notice}</p><div className="form-actions"><button className="button" disabled={saving}>{saving ? '등록 중…' : '댓글 등록'}<Icon name="arrow" size={17} /></button></div></form>
    </section>
  </>}</div>;
}

function Assistant() {
  return <div className="assistant-page"><span className="assistant-icon"><Icon name="spark" size={34} /></span><span className="eyebrow muted">YOUR LEARNING PARTNER</span><h1>배움에 든든한 동료가 생겨요.</h1><p>게시판의 이야기를 바탕으로 답을 찾고,<br />질문을 더 선명하게 만드는 AI 도우미를 준비하고 있어요.</p><div className="assistant-features">{[['01', '근거가 있는 답변', '관련 게시글을 검색하고 출처와 함께 답해요.'], ['02', '새 질문을 위한 힌트', '비슷한 글을 확인하고 제목과 태그를 제안해요.'], ['03', '긴 이야기의 핵심', '게시글과 댓글의 흐름을 간결하게 정리해요.']].map(([number, title, body]) => <div key={number}><span>{number}</span><h2>{title}</h2><p>{body}</p></div>)}</div><div className="assistant-notice">현재는 Day 1 게시판 단계예요. AI 기능은 다음 학습 단계에서 연결합니다.</div><Link to="/" className="button">게시판 둘러보기<Icon name="arrow" size={18} /></Link></div>;
}

export default function App() {
  return <><Header /><main className="container"><Routes><Route path="/" element={<Home />} /><Route path="/posts/new" element={<NewPost />} /><Route path="/posts/:id" element={<PostDetail />} /><Route path="/assistant" element={<Assistant />} /><Route path="*" element={<div className="empty"><h1>페이지를 찾을 수 없어요.</h1><Link className="button" to="/">게시판으로</Link></div>} /></Routes></main><footer className="footer"><Link className="footer-brand" to="/"><Icon name="leaf" size={18} />정글 보드</Link><span>질문을 나누고, 배움을 연결합니다.</span><small>MADE FOR LEARNING, TOGETHER.</small></footer></>;
}
