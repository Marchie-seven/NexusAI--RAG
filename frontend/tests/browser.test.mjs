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

  const catalog = {
    connected: true,
    default_model: 'qwen3:4b',
    models: [
      { name: 'qwen3:4b', chat: true, thinking: 'required', parameter_size: '4.0B', size_bytes: 2560 * 1024 ** 2 },
      { name: 'bge-m3:latest', embedding: true, chat: false, thinking: 'unsupported' },
    ],
  }
  await page.route(/\/api\/v1\/models(?:\?.*)?$/, route => route.fulfill({ json: { success: true, data: catalog } }))
  await page.route(/\/api\/v1\/models\/status(?:\?.*)?$/, route => route.fulfill({
    json: { success: true, data: { ...catalog, running: [], last_generation: null } },
  }))
  await nav('智能问答')
  await click('刷新本地模型')
  const modelPicker = page.getByRole('combobox', { name: '对话模型' })
  await modelPicker.getByRole('option', { name: 'qwen3:4b', exact: true }).waitFor({ state: 'attached' })
  assert.deepEqual(await modelPicker.locator('option').allTextContents(), ['qwen3:4b'])
  await page.getByText('此模型始终使用内部思考，Ollama 仅支持开启。', { exact: true }).waitFor()
  assert.equal(await page.getByRole('checkbox', { name: '深度思考' }).isDisabled(), true)

  await nav('系统设置')
  await page.getByRole('link', { name: '本地模型管理', exact: true }).click()
  await page.getByText(/4\.0B · 文件 2560\.0 MB/).waitFor()
  await nav('系统设置')
  await page.getByRole('group', { name: '选择主题' }).getByRole('button', { name: '浅色模式' }).click()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'light')
  await page.setViewportSize({ width: 390, height: 844 })
  await screenshot('04-mobile-settings.png')
  let releaseProfile
  const profileReady = new Promise(resolve => { releaseProfile = resolve })
  await page.route('**/api/v1/auth/me', async route => {
    await profileReady
    await route.continue()
  }, { times: 1 })
  await click('打开导航')
  await page.getByRole('link', { name: /测试学员/ }).click()
  try {
    await page.getByRole('main').getByRole('heading', { name: '正在加载', exact: true }).waitFor()
    assert.equal(await page.getByLabel('显示名称').count(), 0)
  } finally {
    releaseProfile()
  }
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

test('长回答可滚动，流式输出尊重手动上滑', { timeout: 30000 }, async (t) => {
  const browser = await launchBrowser()
  t.after(() => browser.close())
  const page = await browser.newPage({ viewport: { width: 1280, height: 720 } })
  const chatId = 'scroll-test'
  const chat = { id: chatId, mode: 'general', title: '滚动回归', model: 'qwen3:4b' }
  const sample = {
    conversation_id: chatId, status: 'completed', citations: [], created_at: '2026-11-28T00:00:00Z',
  }
  const paragraph = '这段学习笔记用于验证多屏回答。它提供足够的内容来检查滚动位置。'
  const previousAnswer = Array.from({ length: 35 }, (_, i) => `${i + 1}\. ${paragraph}\n\n`).join('')
  const items = [
    { ...sample, id: 'previous-question', role: 'user', sequence: 1, content: '请整理笔记' },
    { ...sample, id: 'previous-answer', role: 'assistant', sequence: 2, content: previousAnswer },
  ]
  await page.route('**/api/v1/**', (route) => {
    const path = new URL(route.request().url()).pathname.slice('/api/v1'.length)
    let data = { items: [], total: 0 }
    if (path === '/auth/me') data = { id: 'scroll-user', display_name: '滚动测试', email: 'scroll@example.com' }
    else if (path === '/models') data = { connected: true, default_model: chat.model, models: [] }
    else if (path === '/conversations') data = { items: [chat], total: 1 }
    else if (path === `/conversations/${chatId}`) data = chat
    else if (path === `/conversations/${chatId}/messages`) data = { items, total: items.length }
    return route.fulfill({ json: { success: true, data } })
  })
  await page.addInitScript(() => {
    sessionStorage.setItem('nexusai.access', 'browser-scroll-test')
    const fetch = window.fetch.bind(window)
    window.fetch = (url, options) => {
      if (!String(url).endsWith('/messages/stream')) return fetch(url, options)
      const body = new ReadableStream({
        start(stream) {
          const encoder = new TextEncoder()
          window.pushChatEvent = (name, data) => {
            stream.enqueue(encoder.encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`))
            if (name === 'done') stream.close()
          }
        },
      })
      return Promise.resolve(new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }))
    }
  })

  const base = process.env.NEXUS_E2E_URL || 'http://127.0.0.1:4173'
  const messageArea = page.locator('.chat-scroll')
  const composer = page.locator('.composer')
  const input = page.getByRole('textbox', { name: '输入学习问题' })
  const jump = page.getByRole('button', { name: '跳到最新消息' })
  const waitForBottom = async () => {
    await page.waitForFunction(
      area => area.scrollHeight > area.clientHeight && area.scrollHeight - area.clientHeight - area.scrollTop < 2,
      await messageArea.elementHandle(),
    )
  }
  const checkViewport = async () => {
    const composerBox = await composer.boundingBox()
    const areaBox = await messageArea.boundingBox()
    assert.ok(areaBox.height > 0 && areaBox.y + areaBox.height <= composerBox.y)
    assert.ok(composerBox.y + composerBox.height <= page.viewportSize().height, '输入框应完整位于视口中')
    assert.equal(await page.locator('.workspace-main').evaluate(main => main.scrollHeight - main.clientHeight), 0)
    assert.equal(await messageArea.evaluate(area => getComputedStyle(area).overflowY), 'scroll')
  }
  const push = (name, data) => page.evaluate(([event, payload]) => window.pushChatEvent(event, payload), [name, data])

  await page.goto(`${base}/chat/${chatId}`)
  await page.getByText('请整理笔记', { exact: true }).waitFor()
  await checkViewport()
  await waitForBottom()
  await input.fill('继续补充')
  await page.getByRole('button', { name: '发送问题' }).click()
  await page.waitForFunction(() => typeof window.pushChatEvent === 'function')
  const question = { ...sample, id: 'new-question', role: 'user', sequence: 3, content: '继续补充' }
  const answer = { ...sample, id: 'new-answer', role: 'assistant', sequence: 4, content: '', status: 'generating' }
  const first = '补充第一段\n\n' + previousAnswer
  const second = '\n\n补充第二段\n\n' + previousAnswer
  const third = '\n\n补充第三段\n\n' + previousAnswer
  await push('start', { question, answer })
  await push('delta', { text: first })
  await page.getByText('补充第一段', { exact: true }).waitFor()
  await waitForBottom()
  await checkViewport()

  await messageArea.hover()
  await page.mouse.wheel(0, -40)
  await jump.waitFor()
  const readingTop = await messageArea.evaluate(area => area.scrollTop)
  await push('delta', { text: second })
  await page.getByText('补充第二段', { exact: true }).waitFor()
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  assert.equal(await messageArea.evaluate(area => area.scrollTop), readingTop)

  await jump.click()
  await waitForBottom()
  await push('delta', { text: third })
  await page.getByText('补充第三段', { exact: true }).waitFor()
  await waitForBottom()
  await push('done', { message: { ...answer, content: first + second + third, status: 'completed' } })
  await page.getByRole('button', { name: '发送问题' }).waitFor()
  await waitForBottom()
  await page.setViewportSize({ width: 390, height: 680 })
  await checkViewport()
})
