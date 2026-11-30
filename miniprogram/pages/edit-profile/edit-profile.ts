Component({
  data: {
    avatarUrl: '/image/icon1.jpg',
    userRole: 'student' as 'student' | 'teacher',
    bioLength: 0,
    colleges: ['星算学院', '工程学院', '商学院', '法学院', '星能学院'],
    collegeIndex: 0,
    grades: ['2023级', '2024级', '2025级', '2026级', '2027级'],
    gradeIndex: 0,
    provinces: ['请选择省份', '星河区', '月湾区', '星渡区', '云栖区', '云谷区', '星环区', '云港区', '弦月区', '辰光区', '北辰区', '观星区', '远星区', '银河区'],
    provinceIndex: 0,
    // 自定义picker
    showPickerPopup: false,
    pickerType: '',
    pickerTitle: '',
    pickerRange: [] as string[],
    pickerValue: [0],
    pickerTempIndex: 0,
    studentData: {
      fullname: '演示学员甲',
      studentId: 'demo-001',
      email: 'student@example.invalid',
      phone: '',
      gender: 'secret' as string,
      bio: '热爱编程，喜欢探索新技术。曾担任校学生会技术部部长，熟悉Python和Web开发。',
      hometown: ''
    },
    teacherData: {
      fullname: '演示教员乙',
      teacherId: 'demo-staff-001',
      email: 'faculty@example.invalid',
      phone: '',
      gender: 'secret' as string,
      bio: '从事计算机教学与研究多年，主要研究方向为人工智能与机器学习。',
      hometown: ''
    }
  },
  lifetimes: {
    attached() {
      const app = getApp<IAppOption>()
      let userInfo = app.globalData.userInfo
      if (!userInfo) {
        try { userInfo = wx.getStorageSync('userProfile') } catch (e) {}
      }

      if (userInfo) {
        const role = userInfo.userRole || 'student'
        const baseData = role === 'teacher' ? { ...this.data.teacherData } : { ...this.data.studentData }
        baseData.fullname = userInfo.name || baseData.fullname
        if ('teacherId' in baseData && userInfo.teacherId) {
          baseData.teacherId = userInfo.teacherId
        } else if ('studentId' in baseData && userInfo.studentId) {
          baseData.studentId = userInfo.studentId
        }

        this.setData({
          userRole: role,
          formData: baseData,
          bioLength: baseData.bio.length
        })
      } else {
        this.setData({
          formData: { ...this.data.studentData },
          bioLength: this.data.studentData.bio.length
        })
      }
    }
  },
  methods: {
    onFullnameInput(e: WechatMiniprogram.Input) { this.setData({ 'formData.fullname': e.detail.value }) },
    onEmailInput(e: WechatMiniprogram.Input) { this.setData({ 'formData.email': e.detail.value }) },
    onPhoneInput(e: WechatMiniprogram.Input) { this.setData({ 'formData.phone': e.detail.value }) },
    onHometownInput(e: WechatMiniprogram.Input) { this.setData({ 'formData.hometown': e.detail.value }) },
    onBioInput(e: WechatMiniprogram.Input) {
      const val = e.detail.value
      this.setData({ 'formData.bio': val, bioLength: val.length })
    },
    onCollegeChange(e: WechatMiniprogram.PickerChange) { this.setData({ collegeIndex: Number(e.detail.value) }) },
    onGradeChange(e: WechatMiniprogram.PickerChange) { this.setData({ gradeIndex: Number(e.detail.value) }) },
    onProvinceChange(e: WechatMiniprogram.PickerChange) { this.setData({ provinceIndex: Number(e.detail.value) }) },
    // 自定义选择器
    showPicker(e: WechatMiniprogram.TouchEvent) {
      const type = e.currentTarget.dataset.type as string
      let range: string[] = []
      let title = ''
      let currentIndex = 0

      switch (type) {
        case 'college':
          range = this.data.colleges
          title = '选择学院'
          currentIndex = this.data.collegeIndex
          break
        case 'grade':
          range = this.data.grades
          title = '选择年级'
          currentIndex = this.data.gradeIndex
          break
        case 'province':
          range = this.data.provinces
          title = '选择家乡省份'
          currentIndex = this.data.provinceIndex
          break
        default:
          return
      }

      this.setData({
        showPickerPopup: true,
        pickerType: type,
        pickerTitle: title,
        pickerRange: range,
        pickerValue: [currentIndex],
        pickerTempIndex: currentIndex
      })
    },
    hidePicker() {
      this.setData({ showPickerPopup: false })
    },
    onPickerChange(e: WechatMiniprogram.PickerChange) {
      const { value } = e.detail
      if (!Array.isArray(value)) return
      const pickerValue = value.map(Number)
      this.setData({
        pickerValue,
        pickerTempIndex: pickerValue[0]
      })
    },
    confirmPicker() {
      const type = this.data.pickerType
      const idx = this.data.pickerTempIndex

      switch (type) {
        case 'college': this.setData({ collegeIndex: idx }); break
        case 'grade': this.setData({ gradeIndex: idx }); break
        case 'province': this.setData({ provinceIndex: idx }); break
      }

      this.setData({ showPickerPopup: false })
    },
    onGenderChange(e: WechatMiniprogram.TouchEvent) {
      this.setData({ 'formData.gender': e.currentTarget.dataset.value })
    },
    onUploadAvatar() {
      wx.chooseImage({
        count: 1,
        sizeType: ['compressed'],
        sourceType: ['album', 'camera'],
        success: (res) => {
          this.setData({ avatarUrl: res.tempFilePaths[0] })
        }
      })
    },
    onDefaultAvatar() {
      this.setData({ avatarUrl: '/image/icon1.jpg' })
    },
    onCancel() { wx.navigateBack() },
    onReset() {
      wx.showModal({
        title: '提示',
        content: '确定要重置所有更改吗？',
        success: (res) => { if (res.confirm) wx.navigateBack() }
      })
    },
    onSave() {
      if (!this.data.formData.fullname) {
        wx.showToast({ title: '请输入姓名', icon: 'none' })
        return
      }
      wx.showToast({ title: '个人资料已保存！', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 1000)
    }
  }
})
