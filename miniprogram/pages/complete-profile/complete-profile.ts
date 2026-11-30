Component({
  data: {
    userInfo: { nickName: '', avatarUrl: '' },
    userRole: 'student' as 'student' | 'teacher',
    formData: {
      studentId: 'demo-001',
      teacherId: 'demo-staff-001',
      realName: '',
      college: '',
      grade: '',
      phone: ''
    },
    colleges: [
      '星算学院', '星能学院', '工程学院',
      '外国语学院', '商学院', '星文学院',
      '医学院', '艺术学院', '法学院', '星桥跨学科学院'
    ],
    grades: ['2022级', '2023级', '2024级', '2025级', '2026级'],
    isSubmitting: false,

    // 自定义选择器
    showPickerPopup: false,
    pickerTitle: '',
    pickerRange: [] as string[],
    pickerValue: [0],
    currentPickerType: ''
  },

  lifetimes: {
    attached() {
      const app = getApp<IAppOption>()
      let wxUser = app.globalData.wxUserInfo
      if (!wxUser) {
        try { wxUser = wx.getStorageSync('wxUserInfo') } catch (e) {}
      }
      if (wxUser) {
        this.setData({
          userInfo: { nickName: wxUser.nickName, avatarUrl: wxUser.avatarUrl }
        })
      }
    }
  },

  methods: {
    onRoleChange(e: WechatMiniprogram.TouchEvent) {
      const role = e.currentTarget.dataset.role as 'student' | 'teacher'
      this.setData({
        userRole: role,
        'formData.studentId': '',
        'formData.teacherId': '',
        'formData.grade': ''
      })
    },

    // 显示选择器弹窗
    showPicker(e: WechatMiniprogram.TouchEvent) {
      const type = (e.currentTarget.dataset.type as string)
      const titles: Record<string, string> = { college: '请选择学院', grade: '请选择年级' }
      let range: string[] = []
      let defaultIdx = 0

      if (type === 'college') {
        range = this.data.colleges
        defaultIdx = Math.max(0, range.indexOf(this.data.formData.college))
      } else if (type === 'grade') {
        range = this.data.grades
        defaultIdx = Math.max(0, range.indexOf(this.data.formData.grade))
      }

      this.setData({
        showPickerPopup: true,
        pickerTitle: titles[type] || '请选择',
        pickerRange: range,
        pickerValue: [defaultIdx],
        currentPickerType: type
      })
    },

    hidePicker() { this.setData({ showPickerPopup: false }) },

    onPickerChange(e: WechatMiniprogram.PickerChange) {
      const { value } = e.detail
      if (!Array.isArray(value)) return
      const pickerValue = value.map(Number)
      this.setData({ pickerValue })
    },

    confirmPicker() {
      const idx = this.data.pickerValue[0]
      const type = this.data.currentPickerType
      if (type === 'college') {
        this.setData({ 'formData.college': this.data.colleges[idx] })
      } else if (type === 'grade') {
        this.setData({ 'formData.grade': this.data.grades[idx] })
      }
      this.hidePicker()
    },

    onInputStudentId(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.studentId': e.detail.value })
    },
    onInputTeacherId(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.teacherId': e.detail.value })
    },
    onInputRealName(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.realName': e.detail.value })
    },
    onInputPhone(e: WechatMiniprogram.Input) {
      this.setData({ 'formData.phone': e.detail.value })
    },

    onSubmit() {
      const { studentId, teacherId, realName, college, grade } = this.data.formData
      const isStudent = this.data.userRole === 'student'

      const demo = !studentId && !teacherId && !realName && !college
      if (demo) { wx.showToast({ title: '体验演示将使用默认资料', icon: 'none' }); return }

      this.setData({ isSubmitting: true })

      setTimeout(() => {
        const app = getApp<IAppOption>()
        app.globalData.userInfo = {
          name: realName,
          userRole: this.data.userRole,
          ...(isStudent ? { studentId } : { teacherId }),
          college: college,
          ...(isStudent ? { grade } : {}),
          avatar: this.data.userInfo.avatarUrl,
          phone: this.data.formData.phone || ''
        }
        app.globalData.isLoggedIn = true
        try { wx.setStorageSync('userProfile', app.globalData.userInfo) } catch (e) {}

        wx.showToast({ title: '设置成功', icon: 'success' })
        setTimeout(() => { wx.switchTab({ url: '/pages/index/index' }) }, 800)
      }, 1000)
    }
  }
})
