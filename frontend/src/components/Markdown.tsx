import ReactMarkdown, { type Components } from 'react-markdown'
import remarkBreaks from 'remark-breaks'
import remarkGfm from 'remark-gfm'

// AI 답변 표시용 마크다운. 표·목록·취소선은 remark-gfm, 한 줄 줄바꿈 유지는 remark-breaks(예전 pre-wrap 표시와 같게).
// 답변 안의 HTML은 그리지 않고 버린다(skipHtml). javascript: 같은 위험한 링크는 react-markdown 기본 urlTransform이 지운다.
const components: Components = {
  a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer" />,
  // 넓은 표는 말풍선 밖으로 넘치지 않게 가로 스크롤 상자에 넣는다.
  table: ({ node: _node, ...props }) => <div className="md-table"><table {...props} /></div>,
}

export default function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]} components={components} skipHtml>{text}</ReactMarkdown>
    </div>
  )
}
