import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import { test } from 'node:test'
import { chromium } from 'playwright-core'

function launchBrowser() {
  return chromium.launch({
    channel: process.env.NEXUS_BROWSER_PATH ? undefined : 'msedge',
    executablePath: process.env.NEXUS_BROWSER_PATH,
    args: ['--disable-background-networking', '--disable-component-update', '--no-first-run'],
  })
}

test('浏览器显示邮箱重复提示，使用完整邮箱区分账号', { timeout: 60000 }, async (t) => {
  const browser = await launchBrowser()
  t.after(() => browser.close())
  const page = await browser.newPage()
  const base = process.env.NEXUS_E2E_URL || 'http://127.0.0.1:4173'
  const localPart = 'browser-auth-' + Date.now()
  const email111 = localPart + '@example.com'
  const email222 = localPart + '@example.org'
  const password = 'Project-only password 42'

  async function fillRegistration(name, address) {
    await page.getByLabel('显示名称').fill(name)
    await page.getByLabel('邮箱').fill(address)
    await page.getByLabel('密码', { exact: true }).fill(password)
    await page.getByRole('button', { name: '注册', exact: true }).click()
  }

  async function signIn(target, address, name) {
    await target.getByLabel('邮箱').fill(address)
    await target.getByLabel('密码', { exact: true }).fill(password)
    await target.getByRole('button', { name: '登录', exact: true }).click()
    await target.getByRole('heading', { name: '你好，' + name }).waitFor()
  }

  await page.goto(base + '/register')
  await fillRegistration('111', email111)
  await page.waitForURL(/\/login/)
  await page.getByRole('link', { name: '创建账号' }).click()
  await fillRegistration('222', email111)
  await page.getByText('该邮箱已被注册', { exact: true }).waitFor()
  assert.match(page.url(), /\/register/)

  await fillRegistration('222', email222)
  await page.waitForURL(/\/login/)
  await signIn(page, email222, '222')
  const other = await browser.newPage()
  await other.goto(base + '/login')
  await signIn(other, email111, '111')
})

test('浏览器整合流程：账户、知识库、上传、问答、总结与历史', { timeout: 150000 }, async (t) => {
  const browser = await launchBrowser()
  t.after(() => browser.close())
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.setDefaultTimeout(20000)
  const base = process.env.NEXUS_E2E_URL || 'http://127.0.0.1:4173'
  const address = 'browser-' + Date.now() + '@example.com'
  const password = 'Project-only password 42'
  const artifacts = process.env.NEXUS_BROWSER_ARTIFACTS

  async function screenshot(name) {
    if (!artifacts) return
    await mkdir(artifacts, { recursive: true })
    await page.screenshot({ path: resolve(artifacts, name), animations: 'disabled' })
  }

  async function click(name) {
    await page.getByRole('button', { name, exact: true }).click()
  }

  async function nav(name) {
    await page.getByRole('navigation').getByRole('link', { name, exact: true }).click()
  }

  await page.goto(base)
  await page.getByRole('heading', { name: '欢迎回来' }).waitFor()
  await screenshot('01-login.png')
  await page.getByRole('link', { name: '创建账号' }).click()
  await page.getByLabel('显示名称').fill('测试学员')
  await page.getByLabel('邮箱').fill(address)
  await page.getByLabel('密码', { exact: true }).fill(password)
  await click('注册')
  await page.waitForURL(/\/login/)
  await page.getByLabel('邮箱').fill(address)
  await page.getByLabel('密码', { exact: true }).fill(password)
  await click('登录')
  await page.getByRole('heading', { name: '你好，测试学员' }).waitFor()
  if (await page.getByRole('button', { name: '关闭通知' }).isVisible()) await click('关闭通知')
  await screenshot('02-chat.png')

  await nav('我的知识库')
  await click('新建知识库')
  await page.getByLabel('知识库名称').fill('生物学复习')
  await page.getByLabel('描述', { exact: false }).fill('包含光合作用的课堂笔记')
  await click('保存')
  await click('生物学复习')
  await page.getByRole('dialog').getByText('已就绪文件').waitFor()
  await page.getByRole('link', { name: '管理文件' }).click()
  await page.locator('input[type=file]').setInputFiles({
    name: '光合作用.txt', mimeType: 'text/plain',
    buffer: Buffer.from('光合作用将光能转化为化学能。叶绿体参与这个过程，叶绿素吸收光。', 'utf8'),
  })

  await page.getByText('已完成', { exact: true }).waitFor()
  await click('预览 光合作用.txt')
  await page.getByRole('dialog').getByText(/叶绿素吸收光/).waitFor()
  await click('关闭')
  await click('总结 光合作用.txt')
  await click('生成总结')
  await page.getByRole('dialog').getByRole('heading', { name: '核心知识点' }).waitFor()
  await click('关闭')

  await nav('智能问答')
  await page.getByRole('textbox', { name: '输入学习问题' }).fill('光合作用如何利用光能？')
  await click('发送问题')
  await page.getByRole('button', { name: /光合作用\.txt/ }).waitFor()
  await screenshot('03-answer.png')
  await click('复制回答')
  const clipboard = await page.evaluate(() => navigator.clipboard.readText())
  assert.match(clipboard, /光合作用/)
  await page.getByRole('button', { name: /光合作用\.txt/ }).click()
  await page.getByRole('dialog').getByText(/叶绿素吸收光/).waitFor()
  await click('关闭')
  await click('重新生成')
  await page.getByRole('button', { name: /光合作用\.txt/ }).waitFor()
  await page.getByRole('textbox', { name: '输入学习问题' }).fill('慢速测试：光合作用是什么？')
  await click('发送问题')
  await page.getByText('生成中', { exact: true }).waitFor()
  await click('停止生成')
  await page.getByText('已停止生成', { exact: true }).waitFor()
  await page.getByRole('textbox', { name: '输入学习问题' }).fill('安全渲染测试')
  await page.getByRole('textbox', { name: '输入学习问题' }).press('Enter')
  await page.locator('.markdown pre code .hljs-keyword').first().waitFor()
  await page.locator('.markdown').getByText(/nexusTestMarkup/).waitFor()
  assert.equal(await page.locator('.markdown img').count(), 0)

  await nav('历史对话')
  await click('重命名 光合作用如何利用光能？')
  await page.getByRole('textbox', { name: '标题', exact: true }).fill('课堂复习对话')
  await click('保存')
  await page.getByRole('main').getByRole('link', { name: /课堂复习对话/ }).waitFor()
  await click('删除 课堂复习对话')
  await click('确认删除')
  await page.getByRole('heading', { name: '还没有历史对话' }).waitFor()

  await nav('系统设置')
  await page.getByRole('group', { name: '选择主题' }).getByRole('button', { name: '浅色模式' }).click()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light')
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot('04-mobile-settings.png')
  await click('打开导航')
  await page.getByRole('link', { name: /测试学员/ }).click()
  await page.getByLabel('显示名称').fill('更新昵称')
  await click('保存资料')
  await page.getByText('个人信息已保存。').waitFor()
  await click('打开导航')
  await nav('文件管理')
  await click('删除 光合作用.txt')
  await click('确认删除')
  await page.getByRole('heading', { name: '暂无文件' }).waitFor()
  const transfer = await page.evaluateHandle(() => {
    const result = new DataTransfer()
    result.items.add(new File(['拖拽上传自动化测试资料'], '拖拽验证.md', { type: 'text/markdown' }))
    return result
  })
  await page.locator('.upload-zone').dispatchEvent('drop', { dataTransfer: transfer })
  await transfer.dispose()
  await page.getByText('已完成', { exact: true }).waitFor()
  await click('打开导航')
  await nav('我的知识库')
  await click('删除 生物学复习')
  await click('确认删除')
  await page.getByRole('heading', { name: '还没有知识库' }).waitFor()
  await click('打开导航')
  await page.getByRole('link', { name: /更新昵称/ }).click()
  await click('退出登录')
  await page.getByRole('dialog').getByRole('button', { name: '退出登录', exact: true }).click()
  await page.getByRole('heading', { name: '欢迎回来' }).waitFor()
  assert.deepEqual(errors, [])
})
