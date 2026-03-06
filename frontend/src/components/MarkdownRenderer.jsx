import React from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { CopyOutlined, CheckOutlined } from '@ant-design/icons'
import { Button } from 'antd'
import './MarkdownRenderer.css'

function MarkdownRenderer({ content }) {
  const [copiedIndex, setCopiedIndex] = React.useState(null)

  const handleCopy = async (code, index) => {
    try {
      await navigator.clipboard.writeText(code)
      setCopiedIndex(index)
      setTimeout(() => setCopiedIndex(null), 2000)
    } catch (err) {
      console.error('复制失败:', err)
    }
  }

  return (
    <div className="markdown-renderer">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          table({ children }) {
            return (
              <div className="table-wrapper">
                <table>{children}</table>
              </div>
            )
          },
          code({ node, inline, className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || '')
            const codeIndex = `${node?.position?.start.line || 0}-${node?.position?.start.column || 0}`
            
            if (!inline && match) {
              const code = String(children).replace(/\n$/, '')
              return (
                <div className="code-block-wrapper">
                  <div className="code-block-header">
                    <span className="code-language">{match[1]}</span>
                    <Button
                      type="text"
                      size="small"
                      className="copy-code-btn"
                      icon={copiedIndex === codeIndex ? <CheckOutlined /> : <CopyOutlined />}
                      onClick={() => handleCopy(code, codeIndex)}
                    >
                      {copiedIndex === codeIndex ? '已复制' : '复制'}
                    </Button>
                  </div>
                  <SyntaxHighlighter
                    style={vscDarkPlus}
                    language={match[1]}
                    PreTag="div"
                    {...props}
                  >
                    {code}
                  </SyntaxHighlighter>
                </div>
              )
            }
            return (
              <code className={className} {...props}>
                {children}
              </code>
            )
          },
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  )
}

export default MarkdownRenderer
