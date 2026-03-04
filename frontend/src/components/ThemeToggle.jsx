import { Dropdown } from 'antd'
import { useTheme } from '../context/ThemeContext'
import { SunOutlined, MoonOutlined, LaptopOutlined } from '@ant-design/icons'
import './ThemeToggle.css'

function ThemeToggle() {
  const { theme, changeTheme } = useTheme()

  const items = [
    {
      key: 'light',
      label: '亮色模式',
      icon: <SunOutlined />,
    },
    {
      key: 'dark',
      label: '暗色模式',
      icon: <MoonOutlined />,
    },
    {
      key: 'system',
      label: '跟随系统',
      icon: <LaptopOutlined />,
    },
  ]

  const getIcon = () => {
    switch (theme) {
      case 'light':
        return <SunOutlined />
      case 'dark':
        return <MoonOutlined />
      default:
        return <LaptopOutlined />
    }
  }

  return (
    <Dropdown
      menu={{
        items,
        selectedKeys: [theme],
        onClick: ({ key }) => changeTheme(key),
      }}
      trigger={['click']}
      placement="bottomRight"
    >
      <button className="theme-toggle">
        {getIcon()}
      </button>
    </Dropdown>
  )
}

export default ThemeToggle
