#include "helper.h"
#include "monitor.h"
#include "reg.h"

extern uint32_t instr;
extern char assembly[80];

/* decode I-type instruction with unsigned immediate */
static void decode_imm_type(uint32_t instr) {

	op_src1->type = OP_TYPE_REG;
	op_src1->reg = (instr & RS_MASK) >> (RT_SIZE + IMM_SIZE);
	op_src1->val = reg_w(op_src1->reg);

	op_src2->type = OP_TYPE_IMM;
	op_src2->imm = instr & IMM_MASK;
	op_src2->val = op_src2->imm;

	op_dest->type = OP_TYPE_REG;
	op_dest->reg = (instr & RT_MASK) >> (IMM_SIZE);
}

static inline int32_t sign_ext_16(uint32_t imm) {
	return (int32_t)(int16_t)(imm & 0xffff);
}

make_helper(lui) {

	decode_imm_type(instr);
	write_reg(op_dest->reg, op_src2->val << 16);
	sprintf(assembly, "lui   %s,   0x%04x", REG_NAME(op_dest->reg), op_src2->imm);
}

make_helper(ori) {

	decode_imm_type(instr);
	write_reg(op_dest->reg, op_src1->val | op_src2->val);
	sprintf(assembly, "ori   %s,   %s,   0x%04x", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), op_src2->imm);
}

make_helper(andi) {

	decode_imm_type(instr);
	write_reg(op_dest->reg, op_src1->val & op_src2->val);
	sprintf(assembly, "andi  %s,   %s,   0x%04x", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), op_src2->imm);
}

make_helper(addiu) {

	decode_imm_type(instr);
	int32_t simm = sign_ext_16(op_src2->imm);
	write_reg(op_dest->reg, op_src1->val + (uint32_t)simm);
	sprintf(assembly, "addiu %s,   %s,   %d", REG_NAME(op_dest->reg), REG_NAME(op_src1->reg), simm);
}

make_helper(lb) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t vaddr = op_src1->val + (uint32_t)offset;
	uint32_t paddr = vaddr & 0x7fffffff;
	uint8_t byte = (uint8_t)mem_read(paddr, 1);
	write_reg(op_dest->reg, (uint32_t)(int32_t)(int8_t)byte);
	sprintf(assembly, "lb    %s,   %d(%s)", REG_NAME(op_dest->reg), offset, REG_NAME(op_src1->reg));
}

make_helper(lw) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t vaddr = op_src1->val + (uint32_t)offset;
	Assert((vaddr & 0x3) == 0, "lw address 0x%08x is not word-aligned at $pc = 0x%08x!", vaddr, cpu.pc);
	uint32_t paddr = vaddr & 0x7fffffff;
	write_reg(op_dest->reg, mem_read(paddr, 4));
	sprintf(assembly, "lw    %s,   %d(%s)", REG_NAME(op_dest->reg), offset, REG_NAME(op_src1->reg));
}

make_helper(sb) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t vaddr = op_src1->val + (uint32_t)offset;
	uint32_t paddr = vaddr & 0x7fffffff;
	mem_write(paddr, 1, reg_w(op_dest->reg) & 0xff);
	sprintf(assembly, "sb    %s,   %d(%s)", REG_NAME(op_dest->reg), offset, REG_NAME(op_src1->reg));
}

make_helper(sw) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t vaddr = op_src1->val + (uint32_t)offset;
	Assert((vaddr & 0x3) == 0, "sw address 0x%08x is not word-aligned at $pc = 0x%08x!", vaddr, cpu.pc);
	uint32_t paddr = vaddr & 0x7fffffff;
	mem_write(paddr, 4, reg_w(op_dest->reg));
	sprintf(assembly, "sw    %s,   %d(%s)", REG_NAME(op_dest->reg), offset, REG_NAME(op_src1->reg));
}

make_helper(beq) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t target = cpu.pc + 4 + ((uint32_t)offset << 2);
	if(op_src1->val == reg_w(op_dest->reg)) {
		set_branch_target(target);
	}
	sprintf(assembly, "beq   %s,   %s,   0x%08x", REG_NAME(op_src1->reg), REG_NAME(op_dest->reg), target);
}

make_helper(bne) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t target = cpu.pc + 4 + ((uint32_t)offset << 2);
	if(op_src1->val != reg_w(op_dest->reg)) {
		set_branch_target(target);
	}
	sprintf(assembly, "bne   %s,   %s,   0x%08x", REG_NAME(op_src1->reg), REG_NAME(op_dest->reg), target);
}

make_helper(bgez) {

	decode_imm_type(instr);
	int32_t offset = sign_ext_16(op_src2->imm);
	uint32_t target = cpu.pc + 4 + ((uint32_t)offset << 2);
	if((int32_t)op_src1->val >= 0) {
		set_branch_target(target);
	}
	sprintf(assembly, "bgez  %s,   0x%08x", REG_NAME(op_src1->reg), target);
}
