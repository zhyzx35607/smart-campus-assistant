import { requestRoomFinder } from '../../utils/campus-api'
import type { AvailableRoom, RoomFinderConflict } from '../../utils/campus-api'

function localDateString(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function currentStudentId(): string {
  try {
    const user = getApp<IAppOption>().globalData.userInfo
    return user?.studentId || 'demo-001'
  } catch (error) {
    return 'demo-001'
  }
}

Page({
  data: {
    date: localDateString(),
    startTime: '09:00',
    endTime: '11:00',
    minCapacity: '',
    campuses: ['全部校区', '星轨校区', '晨光校区'],
    campusIndex: 0,
    roomTypes: ['全部类型', '普通教室', '阶梯教室'],
    roomTypeIndex: 0,
    rooms: [] as AvailableRoom[],
    conflicts: [] as RoomFinderConflict[],
    hasSearched: false,
    loading: false,
    errorMessage: ''
  },

  onLoad() {
    this.searchRooms()
  },

  onDateChange(event: WechatMiniprogram.PickerChange) {
    this.setData({ date: event.detail.value as string })
  },

  onStartTimeChange(event: WechatMiniprogram.PickerChange) {
    this.setData({ startTime: event.detail.value as string })
  },

  onEndTimeChange(event: WechatMiniprogram.PickerChange) {
    this.setData({ endTime: event.detail.value as string })
  },

  onCampusChange(event: WechatMiniprogram.PickerChange) {
    this.setData({ campusIndex: Number(event.detail.value) })
  },

  onRoomTypeChange(event: WechatMiniprogram.PickerChange) {
    this.setData({ roomTypeIndex: Number(event.detail.value) })
  },

  onMinCapacityInput(event: WechatMiniprogram.Input) {
    this.setData({ minCapacity: event.detail.value })
  },

  async searchRooms() {
    const { date, startTime, endTime, minCapacity, campuses, campusIndex, roomTypes, roomTypeIndex } = this.data
    if (!date || startTime >= endTime) {
      wx.showToast({ title: '请选择有效的日期和时段', icon: 'none' })
      return
    }
    const capacityValue = minCapacity.trim()
    if (capacityValue && (!/^\d+$/.test(capacityValue) || Number(capacityValue) < 1 || Number(capacityValue) > 1000)) {
      wx.showToast({ title: '最低容量请输入 1–1000 的整数', icon: 'none' })
      return
    }

    this.setData({ loading: true, errorMessage: '', conflicts: [], rooms: [] })
    const result = await requestRoomFinder({
      studentId: currentStudentId(),
      date,
      start: startTime,
      end: endTime,
      campus: campusIndex ? campuses[campusIndex] : undefined,
      roomType: roomTypeIndex ? roomTypes[roomTypeIndex] : undefined,
      minCapacity: capacityValue ? Number(capacityValue) : undefined
    })
    if (!result) {
      this.setData({
        loading: false,
        hasSearched: true,
        errorMessage: '暂时无法连接教室服务，请检查校园服务配置后重试。'
      })
      return
    }
    this.setData({
      loading: false,
      hasSearched: true,
      rooms: result.items,
      conflicts: result.conflicts
    })
  }
})
