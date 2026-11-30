Component({
  data: {
    formData: {
      type: '',
      title: '',
      content: '',
      contact: ''
    },
    feedbackTypes: [
      '功能异常',
      '信息缺失',
      '体验建议',
      '内容错误',
      '其他问题'
    ],
    images: [] as string[],
    isSubmitting: false,
    
    // 自定义选择器
    showPickerPopup: false,
    pickerTitle: '',
    pickerRange: [] as string[],
    pickerValue: [0],
    currentPickerType: ''
  },

  methods: {
    showPicker(e: WechatMiniprogram.TouchEvent) {
      const type = e.currentTarget.dataset.type as string
      const titles: Record<string, string> = { type: '请选择反馈类型' }
      this.setData({
        showPickerPopup: true,
        pickerTitle: titles[type] || '请选择',
        pickerRange: this.data.feedbackTypes,
        pickerValue: [Math.max(0, this.data.feedbackTypes.indexOf(this.data.formData.type))],
        currentPickerType: type
      })
    },

    hidePicker() {
      this.setData({ showPickerPopup: false })
    },

    onPickerChange(e: WechatMiniprogram.PickerChange) {
      const { value } = e.detail
      if (!Array.isArray(value)) return
      const pickerValue = value.map(Number)
      this.setData({ pickerValue })
    },

    confirmPicker() {
      const idx = this.data.pickerValue[0]
      if (this.data.currentPickerType === 'type') {
        this.setData({ [`formData.type`]: this.data.feedbackTypes[idx] })
      }
      this.hidePicker()
    },
    
    onInputTitle(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.title': e.detail.value })
    },
    onInputContent(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.content': e.detail.value })
    },
    onInputContact(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.contact': e.detail.value })
    },

    chooseImage() {
      const remainCount = 3 - this.data.images.length
      wx.chooseMedia({
        count: remainCount,
        mediaType: ['image'],
        success: (res) => {
          const newImages = res.tempFiles.map(file => file.tempFilePath)
          this.setData({ images: [...this.data.images, ...newImages] })
        }
      })
    },

    removeImage(e: WechatMiniprogram.TouchEvent) {
      const index = e.currentTarget.dataset.index
      const newImages = [...this.data.images]
      newImages.splice(index, 1)
      this.setData({ images: newImages })
    },

    onSubmit() {
      const { type, title, content } = this.data.formData

      if (!type) { wx.showToast({ title: '请选择反馈类型', icon: 'none' }); return }
      if (!title) { wx.showToast({ title: '请输入标题', icon: 'none' }); return }
      if (!content) { wx.showToast({ title: '请输入详细描述', icon: 'none' }); return }

      this.setData({ isSubmitting: true })

      setTimeout(() => {
        wx.showToast({ title: '提交成功', icon: 'success' })
        setTimeout(() => { wx.navigateBack() }, 1000)
      }, 1200)
    }
  }
})
