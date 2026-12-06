<template>
  <div class="view-shell">
    <AppTopbar title="产品资料" @open-menu="$emit('open-menu')">
      <template #tabs>
        <span v-if="!detail" class="badge num">{{ items.length }} 件</span>
        <template v-else>
          <span class="topbar-divider" aria-hidden="true"></span>
          <span class="crumb-current">{{ detail.product_name }}</span>
        </template>
      </template>

      <template #actions>
        <template v-if="detail">
          <button type="button" class="btn btn-secondary btn-sm" @click="detail = null">
            <AppIcon name="chevron-left" :size="14" />
            返回列表
          </button>
          <button type="button" class="btn btn-primary btn-sm" @click="useProduct(detail)">
            <AppIcon name="plus" :size="14" />
            用它写笔记
          </button>
        </template>
        <template v-else>
          <div class="search-wrap lib-search">
            <AppIcon name="search" :size="14" class="search-ico" />
            <input
              v-model="query"
              type="search"
              class="input input-sm search-field"
              placeholder="搜索产品名或标题…"
              aria-label="搜索产品"
              @input="scheduleSearch"
            />
          </div>
          <button type="button" class="btn btn-secondary btn-sm" :disabled="loading" @click="loadItems()">
            <AppIcon name="refresh" :size="14" :class="{ spin: loading }" />
            刷新
          </button>
          <button type="button" class="btn btn-primary btn-sm" @click="openCreate">
            <AppIcon name="plus" :size="14" />
            添加产品
          </button>
        </template>
      </template>
    </AppTopbar>

    <div class="view-scroll">
      <div class="container-wide stack-lg">
        <section v-if="detailLoading" class="panel panel-pad">
          <div class="skeleton" style="width: 220px; height: 24px"></div>
          <div class="skeleton" style="width: 100%; height: 180px; margin-top: 16px"></div>
        </section>

        <section v-else-if="detail" class="detail-layout">
          <div class="panel panel-pad stack-md">
            <div class="detail-top">
              <div>
                <span v-if="detail.category" class="badge" style="margin-bottom: 8px">{{ detail.category }}</span>
                <h2 class="page-h1">{{ detail.product_name }}</h2>
                <p v-if="detail.title && detail.title !== detail.product_name" class="page-desc">
                  介绍标题：{{ detail.title }}
                </p>
              </div>
              <button type="button" class="btn btn-danger btn-sm" @click="handleDelete(detail.source_id)">
                <AppIcon name="trash" :size="14" />
                删除
              </button>
            </div>

            <div>
              <h3 class="panel-title" style="margin-bottom: 10px">产品介绍正文</h3>
              <div class="prose detail-body">{{ detail.text }}</div>
            </div>
          </div>

          <aside class="panel panel-pad stack-md">
            <div class="detail-gallery-head">
              <h3 class="panel-title">关联商品图</h3>
              <div class="gallery-head-right">
                <span class="badge num">{{ detail.images?.length || 0 }} 张</span>
                <button type="button" class="btn btn-secondary btn-sm" :disabled="detailUploading" @click="pickDetailImages">
                  <AppIcon name="plus" :size="13" />
                  {{ detailUploading ? '上传中…' : '添加图片' }}
                </button>
              </div>
            </div>
            <div v-if="detail.images && detail.images.length" class="detail-gallery">
              <figure v-for="image in detail.images" :key="image.asset_id || image.url" class="gallery-fig">
                <div class="gallery-frame">
                  <img :src="image.url" :alt="detail.product_name" loading="lazy" decoding="async" />
                  <button
                    v-if="image.asset_id"
                    type="button"
                    class="gallery-del"
                    aria-label="删除这张商品图"
                    @click="handleDeleteImage(image)"
                  >
                    <AppIcon name="close" :size="12" />
                  </button>
                </div>
                <figcaption>{{ imageRoleLabel(image.role) }}</figcaption>
              </figure>
            </div>
            <div v-else class="empty-block" style="padding: 28px 12px">
              <div class="empty-icon"><AppIcon name="image" :size="18" /></div>
              <p class="empty-desc">还没有这件商品的实拍图，可以点「添加图片」上传；不上传时生成笔记会由 AI 补全配图。</p>
            </div>
            <input ref="detailFileInput" type="file" accept="image/*" multiple hidden @change="onDetailImages" />
          </aside>
        </section>

        <template v-else>
          <div v-if="loading && items.length === 0" class="product-grid">
            <div v-for="i in 6" :key="i" class="panel product-card">
              <div class="skeleton" style="width: 100%; aspect-ratio: 4 / 3; border-radius: 0"></div>
              <div style="padding: 14px">
                <div class="skeleton" style="width: 65%; height: 16px"></div>
                <div class="skeleton" style="width: 45%; height: 12px; margin-top: 8px"></div>
              </div>
            </div>
          </div>

          <section v-else-if="items.length === 0" class="panel">
            <div class="empty-block">
              <div class="empty-icon"><AppIcon name="folder" :size="20" /></div>
              <div class="empty-title">{{ query.trim() ? '没有找到匹配的产品资料' : '还没有收录产品资料' }}</div>
              <p class="empty-desc">
                录入产品卖点与介绍后，AI 在生成选题、文案和配图时会自动召回这些真实信息，减少编造。
              </p>
              <button type="button" class="btn btn-primary btn-sm" style="margin-top: 6px" @click="openCreate">
                <AppIcon name="plus" :size="14" />
                添加第一件产品
              </button>
            </div>
          </section>

          <section v-else class="product-grid stagger">
            <article v-for="item in items" :key="item.source_id" class="panel product-card">
              <button type="button" class="product-card-media" @click="openDetail(item)">
                <img v-if="item.cover_url" :src="item.cover_url" :alt="item.product_name" loading="lazy" decoding="async" />
                <span v-else class="product-media-empty">
                  <AppIcon name="image" :size="22" />
                  <span>暂无实拍图</span>
                </span>
                <span v-if="item.category" class="card-cat-badge">{{ item.category }}</span>
              </button>

              <div class="product-card-body">
                <button type="button" class="product-card-title" @click="openDetail(item)">
                  {{ item.product_name }}
                </button>
                <p class="product-card-sub">
                  {{ item.title && item.title !== item.product_name ? item.title : '已收录到产品知识库' }}
                </p>

                <div class="product-card-foot">
                  <button type="button" class="btn btn-secondary btn-sm" @click="useProduct(item)">
                    <AppIcon name="pen" :size="13" />
                    写笔记
                  </button>
                  <div class="product-card-right">
                    <button type="button" class="btn btn-ghost btn-sm" @click="openDetail(item)">详情</button>
                    <button type="button" class="icon-btn" :aria-label="'删除 ' + item.product_name" @click="handleDelete(item.source_id)">
                      <AppIcon name="trash" :size="14" />
                    </button>
                  </div>
                </div>
              </div>
            </article>
          </section>
        </template>
      </div>
    </div>

    <SideDrawer
      :open="showCreate"
      title="添加产品介绍"
      subtitle="写在这里的产品信息会在生成选题、文案和配图时自动引用"
      @close="closeCreate"
    >
      <form id="product-form" class="stack-md" novalidate @submit.prevent="saveProduct">
        <div class="field">
          <label class="field-label" for="kb-name">产品名</label>
          <input
            id="kb-name"
            v-model="form.product_name"
            class="input"
            :aria-invalid="Boolean(errors.product_name)"
            placeholder="例如：20 寸铝框登机行李箱"
            required
            @input="errors.product_name = ''"
          />
          <span v-if="errors.product_name" class="field-error">{{ errors.product_name }}</span>
        </div>

        <div class="field">
          <label class="field-label" for="kb-title">介绍标题</label>
          <input id="kb-title" v-model="form.title" class="input" required placeholder="可以和产品名保持一致" />
          <span class="field-hint">用于在资料列表与召回时标识这份资料；最终笔记标题会在选题阶段生成。</span>
        </div>

        <div class="field">
          <label class="field-label" for="kb-category">品类（可选）</label>
          <input id="kb-category" v-model="form.category" class="input" placeholder="例如：出行箱包 / 家居日用" />
        </div>

        <div class="field">
          <label class="field-label" for="kb-text">产品卖点与介绍正文</label>
          <textarea
            id="kb-text"
            v-model="form.text"
            class="textarea"
            style="min-height: 180px"
            :aria-invalid="Boolean(errors.text)"
            placeholder="填写核心卖点、材质参数、适用人群、使用场景与差异化优势（至少 20 个字）…"
            required
            @input="errors.text = ''"
          ></textarea>
          <span v-if="errors.text" class="field-error">{{ errors.text }}</span>
          <span class="field-hint">信息越具体，AI 生成的卖点与场景越贴近真实商品。</span>
        </div>

        <div class="field">
          <span class="field-label">产品实拍图（可选，可多选）</span>
          <div
            class="upload-drop"
            :class="{ 'is-dragging': dragging }"
            role="button"
            tabindex="0"
            @click="openFilePicker"
            @keydown.enter.prevent="openFilePicker"
            @dragover.prevent="dragging = true"
            @dragleave.prevent="dragging = false"
            @drop.prevent="onDropImages"
          >
            <AppIcon name="image" :size="18" />
            <span class="upload-main">点击选择图片，或把图片拖到这里</span>
            <span class="upload-hint">JPG / PNG / WEBP，单张不超过 10MB</span>
          </div>
          <div v-if="pendingImages.length" class="upload-grid">
            <figure v-for="(image, index) in pendingImages" :key="image.key" class="upload-item">
              <img :src="image.preview" :alt="image.file.name" />
              <button type="button" class="upload-remove" aria-label="移除这张图" @click.stop="removePending(index)">
                <AppIcon name="close" :size="12" />
              </button>
            </figure>
          </div>
          <input ref="fileInput" type="file" accept="image/*" multiple hidden @change="onPickImages" />
        </div>
      </form>

      <template #footer>
        <button type="button" class="btn btn-secondary" @click="closeCreate">取消</button>
        <button type="submit" form="product-form" class="btn btn-primary" :disabled="saving">
          {{ saving ? '保存中…' : '保存产品资料' }}
        </button>
      </template>
    </SideDrawer>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '@/components/AppIcon.vue'
import AppTopbar from '@/components/AppTopbar.vue'
import SideDrawer from '@/components/SideDrawer.vue'
import {
  createKnowledgeItem,
  deleteAsset,
  deleteKnowledgeItem,
  getKnowledgeItem,
  listKnowledge,
  uploadAsset
} from '@/api'
import { apiErrorMessage } from '@/api/client'
import { askConfirm } from '@/stores/confirm'
import { studio } from '@/stores/studio'
import { toast } from '@/stores/toast'

defineOptions({ name: 'LibraryView' })
defineEmits(['open-menu'])

const router = useRouter()

const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']
const MAX_IMAGE_BYTES = 10 * 1024 * 1024

const items = ref([])
const loading = ref(false)
const query = ref('')
const detail = ref(null)
const detailLoading = ref(false)
const showCreate = ref(false)
const saving = ref(false)
const form = reactive({ product_name: '', title: '', category: '', product_id: '', text: '' })
const errors = reactive({ product_name: '', text: '' })

const pendingImages = ref([])
const dragging = ref(false)
const fileInput = ref(null)
const detailFileInput = ref(null)
const detailUploading = ref(false)

let searchTimer = 0
let imageSeed = 0

function imageRoleLabel(role) {
  return { cover: '主图封面', product: '商品实拍', detail: '细节特写', scene: '使用场景' }[role] || '商品图'
}

async function loadItems() {
  loading.value = true
  try {
    const result = await listKnowledge({ q: query.value.trim(), limit: 50 })
    items.value = result.items || []
  } catch (error) {
    toast.error(apiErrorMessage(error, '资料列表加载失败'))
  } finally {
    loading.value = false
  }
}

function scheduleSearch() {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(loadItems, 240)
}

async function openDetail(item) {
  detailLoading.value = true
  detail.value = null
  try {
    detail.value = await getKnowledgeItem(item.source_id)
  } catch (error) {
    toast.error(apiErrorMessage(error, '产品资料读取失败'))
  } finally {
    detailLoading.value = false
  }
}

async function refreshDetail() {
  if (!detail.value?.source_id) return
  try {
    detail.value = await getKnowledgeItem(detail.value.source_id)
  } catch (error) {
    toast.error(apiErrorMessage(error, '产品资料刷新失败'))
  }
}

function openCreate() {
  showCreate.value = true
}

function closeCreate() {
  showCreate.value = false
  clearPending()
}

function openFilePicker() {
  fileInput.value?.click()
}

function onPickImages(event) {
  addImages(Array.from(event.target.files || []))
  event.target.value = ''
}

function onDropImages(event) {
  dragging.value = false
  addImages(Array.from(event.dataTransfer?.files || []))
}

function addImages(files) {
  const accepted = []
  let rejected = ''
  for (const file of files) {
    if (!IMAGE_TYPES.includes(file.type)) {
      rejected = `${file.name} 不是支持的图片格式`
      continue
    }
    if (file.size > MAX_IMAGE_BYTES) {
      rejected = `${file.name} 超过 10MB`
      continue
    }
    accepted.push({ key: `img-${++imageSeed}`, file, preview: URL.createObjectURL(file) })
  }
  if (accepted.length) pendingImages.value = [...pendingImages.value, ...accepted]
  if (rejected) toast.error(rejected)
}

function removePending(index) {
  const [removed] = pendingImages.value.splice(index, 1)
  if (removed) URL.revokeObjectURL(removed.preview)
}

function clearPending() {
  pendingImages.value.forEach((image) => URL.revokeObjectURL(image.preview))
  pendingImages.value = []
}

function validate() {
  if (!form.product_name.trim()) {
    errors.product_name = '请填写产品名'
    return false
  }
  if (form.text.trim().length < 20) {
    errors.text = '产品介绍至少 20 个字，便于模型准确召回'
    return false
  }
  return true
}

async function saveProduct() {
  if (!validate()) return
  saving.value = true
  const queued = pendingImages.value.slice()
  try {
    const created = await createKnowledgeItem({ ...form, title: form.title.trim() || form.product_name.trim() })
    let failed = 0
    for (const image of queued) {
      try {
        await uploadAsset(image.file, {
          product_id: created?.product_id || '',
          product_name: created?.product_name || form.product_name.trim(),
          role: 'product'
        })
      } catch (error) {
        failed += 1
      }
    }
    form.product_name = ''
    form.title = ''
    form.category = ''
    form.product_id = ''
    form.text = ''
    closeCreate()
    await loadItems()
    if (failed) {
      toast.error(`产品已保存，${failed} 张图片上传失败，可在详情里重新上传`)
    } else if (queued.length) {
      toast.success(`产品资料与 ${queued.length} 张商品图已保存`)
    } else {
      toast.success('产品介绍已保存')
    }
  } catch (error) {
    toast.error(apiErrorMessage(error, '保存失败'))
  } finally {
    saving.value = false
  }
}

function pickDetailImages() {
  detailFileInput.value?.click()
}

async function onDetailImages(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!detail.value || !files.length) return
  detailUploading.value = true
  let failed = 0
  for (const file of files) {
    if (!IMAGE_TYPES.includes(file.type) || file.size > MAX_IMAGE_BYTES) {
      failed += 1
      continue
    }
    try {
      await uploadAsset(file, {
        product_id: detail.value.product_id || '',
        product_name: detail.value.product_name || '',
        role: 'product'
      })
    } catch (error) {
      failed += 1
    }
  }
  detailUploading.value = false
  await refreshDetail()
  await loadItems()
  if (failed) {
    toast.error(`${failed} 张图片没有上传成功`)
  } else {
    toast.success('商品图已添加')
  }
}

async function handleDeleteImage(image) {
  if (!image?.asset_id) return
  const ok = await askConfirm({
    title: '删除这张商品图？',
    description: '删除后生成笔记时不再使用这张实拍图，产品介绍正文不受影响。',
    confirmText: '删除图片',
    tone: 'danger'
  })
  if (!ok) return
  try {
    await deleteAsset(image.asset_id)
    await refreshDetail()
    await loadItems()
    toast.success('已删除这张商品图')
  } catch (error) {
    toast.error(apiErrorMessage(error, '删除图片失败'))
  }
}

async function handleDelete(sourceId) {
  const target = items.value.find((item) => item.source_id === sourceId) || detail.value
  const ok = await askConfirm({
    title: '删除这份产品资料？',
    description: `《${target?.product_name || '该产品'}》的卖点与关联图片会从知识库移除，后续生成不再召回。`,
    confirmText: '删除资料',
    tone: 'danger'
  })
  if (!ok) return

  try {
    await deleteKnowledgeItem(sourceId)
    if (detail.value?.source_id === sourceId) detail.value = null
    await loadItems()
    toast.success('已删除产品资料')
  } catch (error) {
    toast.error(apiErrorMessage(error, '删除失败'))
  }
}

function useProduct(item) {
  studio.reset()
  studio.topicDirection = item.product_name || ''
  studio.productId = item.product_id || ''
  studio.sourceId = item.source_id || ''
  router.push('/studio')
}

onMounted(loadItems)

onBeforeUnmount(() => {
  clearTimeout(searchTimer)
  clearPending()
})
</script>

<style scoped>
.crumb-current {
  max-width: 320px;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.lib-search {
  width: 220px;
}

.lib-search .search-field {
  width: 100%;
}

.product-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 16px;
}

.product-card {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease);
}

.product-card:hover {
  border-color: var(--border-strong);
  box-shadow: var(--shadow-sm);
}

.product-card-media {
  position: relative;
  width: 100%;
  aspect-ratio: 4 / 3;
  padding: 0;
  border: 0;
  border-bottom: 1px solid var(--border-subtle);
  background: var(--bg-inset);
  overflow: hidden;
}

.product-card-media img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform var(--dur-slow) var(--ease);
}

.product-card:hover .product-card-media img {
  transform: scale(1.03);
}

.product-media-empty {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--ink-4);
  font-size: var(--text-2xs);
}

.card-cat-badge {
  position: absolute;
  top: 10px;
  left: 10px;
  padding: 2px 8px;
  border-radius: var(--r-xs);
  background: rgba(255, 255, 255, 0.94);
  border: 1px solid var(--border);
  font-size: var(--text-2xs);
  font-weight: 600;
  color: var(--ink-2);
}

.product-card-body {
  padding: 14px 16px 16px;
  flex: 1;
  display: flex;
  flex-direction: column;
}

.product-card-title {
  border: 0;
  padding: 0;
  background: transparent;
  text-align: left;
  font-size: var(--text-base);
  font-weight: 650;
  color: var(--ink);
  line-height: 1.4;
}

.product-card-title:hover {
  color: var(--accent-strong);
}

.product-card-sub {
  margin-top: 4px;
  font-size: var(--text-xs);
  color: var(--ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-card-foot {
  margin-top: auto;
  padding-top: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.product-card-right {
  display: flex;
  align-items: center;
  gap: 2px;
}

.detail-layout {
  display: grid;
  grid-template-columns: minmax(0, 7fr) minmax(280px, 5fr);
  gap: 20px;
  align-items: start;
}

.detail-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--border-subtle);
}

.detail-body {
  white-space: pre-wrap;
}

.detail-gallery-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.gallery-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.detail-gallery {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.gallery-fig {
  margin: 0;
}

.gallery-frame {
  position: relative;
  border-radius: var(--r-md);
  border: 1px solid var(--border);
  background: var(--bg-inset);
  overflow: hidden;
  aspect-ratio: 1;
}

.gallery-frame img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.gallery-del {
  position: absolute;
  top: 6px;
  right: 6px;
  width: 22px;
  height: 22px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.92);
  color: var(--ink-3);
  opacity: 0;
  transition:
    opacity var(--dur) var(--ease),
    color var(--dur) var(--ease);
}

.gallery-fig:hover .gallery-del,
.gallery-del:focus-visible {
  opacity: 1;
}

.gallery-del:hover {
  color: var(--danger);
  border-color: currentColor;
}

.upload-drop {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 18px 12px;
  border: 1px dashed var(--border-strong);
  border-radius: var(--r-md);
  background: var(--bg-inset);
  color: var(--ink-3);
  cursor: pointer;
  text-align: center;
  transition:
    border-color var(--dur) var(--ease),
    background var(--dur) var(--ease);
}

.upload-drop:hover,
.upload-drop.is-dragging,
.upload-drop:focus-visible {
  border-color: var(--accent);
  outline: none;
}

.upload-main {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--ink-2);
}

.upload-hint {
  font-size: var(--text-2xs);
  color: var(--ink-4);
}

.upload-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(76px, 1fr));
  gap: 8px;
  margin-top: 10px;
}

.upload-item {
  position: relative;
  margin: 0;
  aspect-ratio: 1;
  border-radius: var(--r-xs);
  border: 1px solid var(--border);
  overflow: hidden;
  background: var(--bg-inset);
}

.upload-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.upload-remove {
  position: absolute;
  top: 3px;
  right: 3px;
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: rgba(255, 255, 255, 0.92);
  color: var(--ink-2);
}

.upload-remove:hover {
  color: var(--danger);
}

.gallery-fig figcaption {
  margin-top: 6px;
  font-size: var(--text-2xs);
  font-weight: 500;
  color: var(--ink-3);
}

@media (max-width: 960px) {
  .detail-layout {
    grid-template-columns: 1fr;
  }

  .lib-search {
    width: 160px;
  }
}
</style>
