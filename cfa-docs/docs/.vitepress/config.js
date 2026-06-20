import { defineConfig } from 'vitepress'

export default defineConfig({
  title: 'CFA数字盘古',
  description: '认知架构交互式文档站',
  
  themeConfig: {
    logo: '/logo.svg',
    
    nav: [
      { text: '📊 系统概览', link: '/' },
      { text: '💬 盘古对话', link: '/agent/chat' },
      { text: '🛡️ 授权与白名单', link: '/agent/auth' },
      { text: '⚙️ 子进程管理', link: '/agent/process' },
      { text: '🔧 自动修复', link: '/agent/repair' },
      { text: '📈 性能监控', link: '/agent/performance' },
      { text: '🔄 运行模式', link: '/agent/runtime-mode' },
      { text: '🔒 安全防护', link: '/agent/unified-security' },
      { text: '⚔️ 黑客攻防', link: '/agent/hacking' },
      { text: '📈 股票量化', link: '/agent/quant' },
    ],

    sidebar: {
      '/agent/': [
        {
          text: '📊 系统概览',
          items: [
            { text: '首页概览', link: '/' },
          ]
        },
        {
          text: '💬 盘古对话',
          items: [
            { text: '对话系统', link: '/agent/chat' },
          ]
        },
        {
          text: '🛡️ 授权与白名单',
          items: [
            { text: '认证与授权', link: '/agent/auth' },
          ]
        },
        {
          text: '⚙️ 子进程管理',
          items: [
            { text: '进程管理', link: '/agent/process' },
          ]
        },
        {
          text: '🔧 自动修复',
          items: [
            { text: '自动修复系统', link: '/agent/repair' },
          ]
        },
        {
          text: '📈 性能监控',
          items: [
            { text: '性能监控', link: '/agent/performance' },
          ]
        },
        {
          text: '🔄 运行模式',
          items: [
            { text: '运行模式管理', link: '/agent/runtime-mode' },
          ]
        },
        {
          text: '🔒 安全防护体系',
          items: [
            { text: '统一方案v2.2', link: '/agent/unified-security' },
            { text: 'Sentry方案P1-P7', link: '/agent/sentry-p1p7-analysis' },
            { text: 'ADS方案P1-P7', link: '/agent/ads-p1p7-analysis' },
          ]
        },
        {
          text: '⚔️ 黑客攻防系统',
          items: [
            { text: '黑客攻防v3.0', link: '/agent/hacking' },
          ]
        },
        {
          text: '📈 股票量化系统',
          items: [
            { text: '量化系统概览', link: '/agent/quant' },
          ]
        },
      ],
    },

    socialLinks: [
      { icon: 'github', link: 'https://github.com/your-org/cfa' }
    ],

    footer: {
      message: 'CFA数字盘古认知架构',
      copyright: 'Created by BossR'
    }
  },

  markdown: {
    lineNumbers: true,
  }
})
