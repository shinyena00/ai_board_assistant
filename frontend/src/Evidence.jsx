export function sourceLink(source) {
  if (typeof source !== 'string') return null;
  try {
    const url = new URL(source);
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : null;
  } catch {
    return null;
  }
}

function sourceLabel(source) {
  const link = sourceLink(source);
  if (link) {
    const url = new URL(link);
    return `${url.hostname}${url.pathname}`;
  }
  // 개인 컴퓨터의 폴더 경로는 화면에 노출하지 않고 문서 이름만 표시합니다.
  return String(source).replace(/^.*[\\/]/, '');
}

export function SourceList({ sources = [] }) {
  if (!sources.length) return null;
  return <ul className="source-list">{sources.map((source, index) => {
    const link = sourceLink(source);
    return <li key={`${source}-${index}`}>{link
      ? <a href={link} target="_blank" rel="noopener noreferrer" title={source}>{sourceLabel(source)} <span aria-hidden="true">↗</span></a>
      : <span>{sourceLabel(source)}</span>}</li>;
  })}</ul>;
}

export function EvidenceBadge({ evidence }) {
  if (!evidence) return <span className="evidence-badge neutral">직접 작성한 경험</span>;
  return <div className="evidence-badges">
    {evidence.project && <span className="project-badge">{evidence.project}</span>}
    <span className={`evidence-badge ${evidence.verified_for_draft ? 'verified' : 'review'}`}>
      {evidence.verified_for_draft ? '근거 확인' : '확인할 내용 있음'}
    </span>
  </div>;
}

export function EvidenceDetails({ evidence }) {
  if (!evidence) return <div className="evidence-panel"><h2>경험의 근거를 남겨주세요</h2><p>담당 역할과 결과를 확인할 수 있는 링크나 기록을 본문·댓글에 추가하면 더 구체적으로 정리할 수 있어요.</p></div>;
  return <section className="evidence-panel">
    <div className="evidence-panel-heading"><h2>이 경험의 근거</h2><EvidenceBadge evidence={evidence} /></div>
    <p className="evidence-status">{evidence.evidence_status}</p>
    <SourceList sources={evidence.sources} />
    {!!evidence.cautions?.length && <div className="evidence-cautions"><h3>작성 전에 확인할 내용</h3><ul>{evidence.cautions.map((caution, index) => <li key={index}>{caution}</li>)}</ul></div>}
  </section>;
}
